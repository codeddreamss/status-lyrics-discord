# status-lyrics-discord
contact @2mqh on discord for support 

# Discord Spotify Lyrics Status Sync

This script synchronizes the real-time lyrics of the song you are currently listening to on Spotify to your Discord custom status bubble. It uses the Windows Media SDK for extremely low-latency playback position tracking.

## Prerequisites
- Windows 10 or 11 (required for Windows Media SDK support)
- Python 3.8 or higher
- Spotify Desktop application (running and playing music)

## Setup Instructions

### 1. Install Dependencies
Open a command prompt or PowerShell in this directory and install the required Python packages:

```bash
pip install -r requirements.txt
```

### 2. Configure Credentials

1. **Create the `.env` file:** 
   Rename `.env.example` to `.env` (or copy it). If you already have a `.env` file, open it in a text editor.

2. **Get your Discord Token:**
   > **Warning:** Never share your Discord token with anyone. It gives full access to your account.
   - Open Discord in your web browser (not the desktop app).
   - Press `F12` to open Developer Tools.
   - Go to the **Network** tab.
   - Type in a chat or interact with Discord to generate network requests.
   - Look for a request named `science` or `typing` or `messages` and click on it.
   - Scroll down to the **Request Headers** section and look for `authorization`.
   - Copy the value (it should look like a long string of letters and numbers) and paste it into `.env` as `DISCORD_TOKEN=your_token_here`.

3. **Get your Spotify `sp_dc` Cookie:**
   - Open [Spotify Web Player](https://open.spotify.com/) in an incognito/private browser window.
   - Log in to your account.
   - Press `F12` to open Developer Tools.
   - Go to the **Application** tab (or **Storage** tab in Firefox).
   - Expand the **Cookies** section and click on `https://open.spotify.com`.
   - Find the cookie named `sp_dc` and copy its Value.
   - Paste it into `.env` as `SPOTIFY_SP_DC=your_sp_dc_here`.

## Running the Script

Once your `.env` is configured, you can start the sync engine:

```bash
python main.py
```

The script will automatically detect when Spotify is playing, fetch the lyrics from LrcLib, track your playback position using the Windows Media SDK, and update your Discord status in real-time.

## Troubleshooting

- **No lyrics for a song?** The script relies on LrcLib to find synced lyrics. If it can't find exact synced lyrics for the song, it will default to showing "Artist - Track" instead.
- **winsdk not available?** Make sure you are on Windows 10/11 and have installed the requirements using `pip install -r requirements.txt`.
