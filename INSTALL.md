# 🛠️ AI Content Studio - Complete Installation Guide

This guide will walk you through the complete installation process from scratch, including how to install required system dependencies like FFmpeg.

## Step 1: System Requirements

Before touching the code, you need to ensure three core dependencies are installed on your computer:

### 1. Python 3.12
- **Windows:** Download from [python.org](https://www.python.org/downloads/). During the installer, **ensure you check the box that says "Add Python to PATH"**.
- **Mac (Apple Silicon, macOS 14 or newer):** Install the pinned Python version with Homebrew: `brew install python@3.12`. Confirm `python3.12 --version` and `uname -m` (expected: `arm64`). The pinned PyTorch version requires macOS 14+ on Apple Silicon; Intel Macs and older macOS versions have not been validated.

### 2. Node.js (v22+)
- Download and install the LTS version from [nodejs.org](https://nodejs.org/). This will install both `node` and `npm`.

### 3. FFmpeg (Crucial Step)
FFmpeg is the video processing engine that slices, crops, and burns subtitles into the videos. If this is not installed, the app **will crash** during video generation.

**Windows Installation:**
1. Download a Windows build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/ffmpeg-git-full.7z).
2. Extract the folder using 7-Zip or WinRAR.
3. Rename the extracted folder to `ffmpeg` and move it to the root of your `C:\` drive (so it sits at `C:\ffmpeg`).
4. **Add to PATH:** 
   - Press the Windows Key and search for "Environment Variables".
   - Click "Edit the system environment variables".
   - Click the "Environment Variables..." button at the bottom.
   - Under "System variables", find the variable named `Path`, select it, and click "Edit".
   - Click "New" and paste: `C:\ffmpeg\bin`
   - Click OK on all windows to save.
   - *Restart your computer or terminal to apply the changes.*

**Mac Installation:**
```bash
brew install ffmpeg-full
export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH"
ffmpeg -hide_banner -filters | grep -E '[[:space:]]subtitles[[:space:]]'
```
The standard Homebrew `ffmpeg` formula may omit libass and fail to burn captions. Keep the full build first on your PATH when launching the backend (add the export to your shell profile for later sessions).

---

## Step 2: Backend Setup (FastAPI & AI Pipeline)

The backend handles the AI video processing, downloading, and API interactions.

1. Open a terminal and navigate to the root directory of this project:
   ```bash
   cd AI-Content-Studio
   ```

2. Create a virtual environment to isolate the Python dependencies:
   ```bash
   python -m venv .venv  # Windows / Linux, with Python 3.12 selected
   # On macOS use: python3.12 -m venv .venv
   ```

3. Activate the virtual environment:
   - **Windows:** `.venv\Scripts\activate`
   - **Mac/Linux:** `source .venv/bin/activate`

4. Install all required Python packages (FastAPI, yt-dlp, whisper, etc.):
   ```bash
   python -m pip install -r requirements.txt
   python -m pip check
   ```

---

## Step 3: Frontend Setup (Next.js Dashboard)

The frontend provides the sleek UI and dashboard to control the AI tools.

1. Open a **new, separate terminal window** (leave the backend one open).
2. Navigate to the `web` folder inside the project:
   ```bash
   cd AI-Content-Studio/web
   ```
3. Install the Node modules:
   ```bash
   npm ci
   ```

---

## Step 4: Running the Studio

To run AI Content Studio, you need to run **both** servers simultaneously.

**Terminal 1 (Backend):**
Ensure your virtual environment is active (you should see `(.venv)` in the prompt).
For local HTTP only, set `STUDIO_SECURE_COOKIES=false` (Windows CMD:
`set STUDIO_SECURE_COOKIES=false`; PowerShell: `$env:STUDIO_SECURE_COOKIES="false"`;
macOS/Linux: `export STUDIO_SECURE_COOKIES=false`). Then run:
```bash
python server/main.py
```
*(The backend runs on http://127.0.0.1:8008.)* Before opening the Studio, visit `http://127.0.0.1:8008/health`. It should return JSON containing `status: ok`. If it does not, check the backend terminal for the first error (do not share keys or tokens). Keep that terminal running.

**Terminal 2 (Frontend):**
Navigate to the `web` folder, then run:
```bash
npm run dev -- --hostname 127.0.0.1
```
*(The frontend runs on http://localhost:3000)*

---

## Step 5: Setting Up Your API Keys

1. Open your browser and go to `http://localhost:3000`.
2. On the sign-in page, privately copy the token from `data/studio-token` in the repository root (or use your configured `STUDIO_API_TOKEN`).
3. Open **Settings** and paste in your **Google Gemini API Key** (You can get a free one from [Google AI Studio](https://aistudio.google.com/)).
4. Click **Save Settings**.

**🎉 You're all set! Head over to the Magic Clipper or Podcast Studio tabs to start creating viral AI content!**
