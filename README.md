# HPi Surveillance Map Generator

A local Windows desktop tool for HP Investigations. Point it at a folder of surveillance photos. It reads GPS from the JPEG EXIF, lets you note what the subject was doing, and writes a map plus a PDF report on this computer.

The window is CustomTkinter. The map is a Folium HTML file. The report is a letter-size PDF.

## Install

Python 3.10 or newer.

```powershell
cd "C:\Projects\HPi Surveillance Map Generator"
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

Double-click `HPi Surveillance Map Generator.bat`. It activates `venv` in this folder and starts the window.

From this folder you can also run:

```powershell
.\venv\Scripts\Activate.ps1
python surveillance_map_gui.py
```

The photo folder starts at `C:\Users\username\Pictures\Surveillance_Photos`. The output folder starts at `C:\Users\username\Pictures\Surveillance_Maps`, and the app creates that folder if it is missing. Use Browse to pick other folders. There is no account and no telemetry. Opening the finished map loads OpenStreetMap tiles in the browser. Each GPS cell in the PDF is a link to Google Maps.

## What the program does

- Scan Folder reads `.jpg` and `.jpeg` files in the photo folder. Other file types are skipped.
- A photo with GPS latitude and longitude is listed and checked. A photo without GPS is listed in gray and left unchecked.
- Each row has an Include box and a note for subject activity.
- Generate Map & PDF uses the checked photos that have GPS.
- The map is `map_YYYYMMDD_HHMMSS.html` in the output folder. Each marker popup shows the filename, a photo, and the note. The map opens in the browser after the PDF is written.
- The report is `Report_YYYYMMDD_HHMMSS.pdf`. It has the logo, the time it was generated, a short summary, and one row per photo: thumbnail, filename, EXIF timestamp, GPS coordinates, and the note.
- The map and the PDF stay in the output folder. This repository ignores `*.html` and `*.pdf`, so generated reports are not committed.

## Layout

```
surveillance_map_gui.py              window, scan, map, and PDF
HPi Surveillance Map Generator.bat   launcher
requirements.txt
assets/logo.png                      window and PDF logo
docs/                                local run notes
archive/                             older drafts
```
