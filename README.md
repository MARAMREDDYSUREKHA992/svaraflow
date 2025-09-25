# svaraflow
## System Dependencies

This project requires the following system-level tools to be installed:

* **FFmpeg:** Essential for audio processing, especially for the multi-speaker podcast feature. It includes the `ffprobe` utility which the application uses.

    **Installation Instructions:**

    * **Debian/Ubuntu (e.g., Crostini on Chromebooks, WSL):**
        ```bash
        sudo apt update
        sudo apt install ffmpeg
        ```
    * **macOS (using Homebrew):**
        ```bash
        brew install ffmpeg
        ```
    * **Windows (recommended: Chocolatey or Scoop):**
        * **Chocolatey:** `choco install ffmpeg`
        * **Scoop:** `scoop install ffmpeg`
        * *(Alternatively, manual installation and PATH setup - see FFmpeg website for details)*

**Important:** After installing FFmpeg, remember to restart your terminal and/or your Python backend server to ensure the `ffprobe` executable is found in your system's PATH. 
  