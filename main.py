import os
import time
import sys
import logging
import win32gui
import win32process
import psutil
import requests
import re
import asyncio
from urllib.parse import quote
from dotenv import load_dotenv

HAS_WINSDK = False
SessionManager = None
try:
    from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as SessionManager
    HAS_WINSDK = True
except ImportError:
    try:
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as SessionManager
        HAS_WINSDK = True
    except ImportError:
        pass

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='debug.log',
    filemode='a'
)
logger = logging.getLogger(__name__)

load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
SPOTIFY_SP_DC = os.getenv("SPOTIFY_SP_DC")

if not DISCORD_TOKEN:
    logger.error("Missing DISCORD_TOKEN in .env file.")
    sys.exit(1)

DISCORD_HEADERS = {
    "Authorization": DISCORD_TOKEN,
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


_winsdk_manager = None

async def get_spotify_position_winsdk():
    global _winsdk_manager
    if not HAS_WINSDK:
        return None, True
    try:
        if _winsdk_manager is None:
            _winsdk_manager = await SessionManager.request_async()
            
        sessions = _winsdk_manager.get_sessions()
        for session in sessions:
            try:
                src = session.source_app_user_model_id
                if "spotify" in src.lower():
                    timeline = session.get_timeline_properties()
                    pos_ms = timeline.position.total_seconds() * 1000
                    is_playing = session.get_playback_info().playback_status == 4
                    return pos_ms, is_playing
            except:
                continue
                
        session = _winsdk_manager.get_current_session()
        if session:
            timeline = session.get_timeline_properties()
            pos_ms = timeline.position.total_seconds() * 1000
            is_playing = session.get_playback_info().playback_status == 4
            return pos_ms, is_playing
    except Exception as e:
        pass
    return None, True


class DiscordStatus:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DISCORD_HEADERS)
        self.last_status = None

    def set_status(self, text):
        if text == self.last_status:
            return
        try:
            payload = {"custom_status": {"text": text[:128] if text else ""}}
            r = self.session.patch(
                "https://discord.com/api/v9/users/@me/settings",
                json=payload,
                timeout=5
            )
            if r.status_code == 200:
                self.last_status = text
                logger.info(f"Status: {text}")
            elif r.status_code == 429:
                retry = r.json().get("retry_after", 2)
                logger.warning(f"Rate limited. Waiting {retry}s...")
                time.sleep(retry)
            else:
                logger.error(f"Discord error: {r.status_code}")
        except Exception as e:
            logger.error(f"Status update error: {e}")

    def clear_status(self):
        if self.last_status is None:
            return
        try:
            self.session.patch(
                "https://discord.com/api/v9/users/@me/settings",
                json={"custom_status": None},
                timeout=5
            )
            self.last_status = None
            logger.info("Status cleared.")
        except:
            pass


class LyricsEngine:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "SpotifyLyricsRPC/1.0"})

    def get_synced_lyrics(self, title_win):
        try:
            parts = title_win.split(" - ", 1)
            if len(parts) < 2:
                return None
            artist = parts[0].replace("_offline", "").replace("_", " ").strip()
            track = parts[1].replace("_offline", "").replace("_", " ").strip()

            url = f"https://lrclib.net/api/get?artist={quote(artist)}&track={quote(track)}"
            r = self.session.get(url, timeout=10)

            if r.status_code != 200:
                logger.info(f"Fuzzy search: {artist} - {track}")
                url = f"https://lrclib.net/api/search?q={quote(f'{artist} {track}')}"
                r = self.session.get(url, timeout=10)
                if r.status_code == 200:
                    results = r.json()
                    data = next((res for res in results if res.get('syncedLyrics')), None)
                    if not data:
                        return None
                else:
                    return None
            else:
                data = r.json()

            if data.get('syncedLyrics'):
                lines = []
                for line in data['syncedLyrics'].splitlines():
                    match = re.search(r'\[(\d+):(\d+(?:\.\d+)?)\](.*)', line)
                    if match:
                        m, s, words = match.groups()
                        ms = (int(m) * 60 + float(s)) * 1000
                        lines.append({'startTimeMs': ms, 'words': words.strip()})
                logger.info(f"Found {len(lines)} lyric lines.")
                return lines
            return None
        except Exception as e:
            logger.error(f"Lyrics error: {e}")
            return None


_spotify_pids = set()
_last_pid_check = 0

def get_spotify_window_title():
    global _spotify_pids, _last_pid_check
    current_time = time.time()
    
    if current_time - _last_pid_check > 10:
        new_pids = set()
        for proc in psutil.process_iter(['name', 'pid']):
            try:
                name = proc.info.get('name')
                if name and 'spotify' in name.lower():
                    new_pids.add(proc.info['pid'])
            except:
                pass
        _spotify_pids = new_pids
        _last_pid_check = current_time

    if not _spotify_pids:
        return None

    titles = []
    def enum_windows(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid in _spotify_pids:
                    title = win32gui.GetWindowText(hwnd)
                    if title:
                        titles.append(title)
            except:
                pass

    win32gui.EnumWindows(enum_windows, None)
    for t in titles:
        if " - " in t:
            return t
    return None


async def main():
    lyrics_engine = LyricsEngine()
    discord = DiscordStatus()

    last_track = None
    lyrics_lines = None
    last_lyric = None

    ref_pos_ms = 0
    ref_time = None
    is_playing = True

    logger.info("Lyrics Status Engine Ready. Listening...")

    try:
        while True:
            try:
                title_win = get_spotify_window_title()

                if not title_win or title_win == "Spotify":
                    discord.clear_status()
                    last_track = None
                    ref_time = None
                    await asyncio.sleep(3)
                    continue

                if title_win != last_track:
                    logger.info(f"Now playing: {title_win}")
                    last_track = title_win
                    last_lyric = None
                    ref_time = None
                    lyrics_lines = await asyncio.to_thread(lyrics_engine.get_synced_lyrics, title_win)
                    if lyrics_lines:
                        logger.info("Lyrics synced!")
                    else:
                        logger.warning(f"No lyrics for: {title_win}")

                winsdk_pos, winsdk_playing = await get_spotify_position_winsdk()
                if winsdk_pos is not None:
                    ref_pos_ms = winsdk_pos
                    ref_time = time.time()
                    is_playing = winsdk_playing

                if ref_time is not None:
                    elapsed = (time.time() - ref_time) * 1000 if is_playing else 0
                    pos_ms = ref_pos_ms + elapsed
                else:
                    pos_ms = 0

                logger.debug(f"pos={int(pos_ms)}ms winsdk={'ok' if winsdk_pos is not None else 'miss'}")

                current_lyric = ""
                if lyrics_lines and pos_ms > 0:
                    for line in lyrics_lines:
                        if line['startTimeMs'] <= pos_ms:
                            current_lyric = line['words']
                        else:
                            break

                if current_lyric != last_lyric:
                    if current_lyric:
                        asyncio.create_task(asyncio.to_thread(discord.set_status, current_lyric))
                    else:
                        asyncio.create_task(asyncio.to_thread(discord.set_status, title_win))
                    
                    os.system("cls" if os.name == "nt" else "clear")
                    if title_win and " - " in title_win:
                        author, song = title_win.split(" - ", 1)
                    else:
                        author = "Unknown"
                        song = title_win if title_win else "Unknown"
                    
                    print(f'song: "{song}"')
                    print(f'author: "{author}"')
                    print(f'current lyrics "{current_lyric}"')

                    last_lyric = current_lyric

                await asyncio.sleep(0.15)

            except Exception as e:
                logger.error(f"Loop error: {e}")
                await asyncio.sleep(3)

    except KeyboardInterrupt:
        logger.info("Stopping... clearing status.")
        discord.clear_status()


if __name__ == "__main__":
    asyncio.run(main())
