# capcut-claude

Private Claude plugin with one skill, `/capcut-edit`: Claude edits short vertical gaming videos by writing CapCut's own
project files. It runs only in the Claude desktop app on this Windows PC, with CapCut 9.5.0 installed.

## Install

1. **Python 3** with numpy and Pillow:
   ```powershell
   py -m pip install numpy Pillow
   ```
2. **ffmpeg** (the "essentials" build is enough). Note where `ffmpeg.exe` is; `ffprobe.exe` must be next to it.
3. **GitHub access** for the private repo (once):
   ```powershell
   gh auth login
   ```
   ```powershell
   gh auth setup-git
   ```
4. **The two install commands** (PowerShell), then start a new Claude chat:
   ```powershell
   claude plugin marketplace add d4wgs/capcut-claude
   ```
   ```powershell
   claude plugin install capcut-editor@capcut-claude
   ```
5. In CapCut, make an empty project named `capcut-edit base` and leave it empty. New videos start as a copy of it.
6. Type `/capcut-edit` in a chat. The first run checks the setup and asks for your folders (ffmpeg, work folder, cleared
   sounds, fonts). They are saved in `%USERPROFILE%\.capcut-edit\settings.json` (see `settings.example.json`), never in this repo.

## Update

```powershell
claude plugin marketplace update capcut-claude
```
```powershell
claude plugin update capcut-editor@capcut-claude
```
Then start a new Claude chat.

After a CapCut update the builder may warn that the format changed: ask Claude to run the template updater before installing.
