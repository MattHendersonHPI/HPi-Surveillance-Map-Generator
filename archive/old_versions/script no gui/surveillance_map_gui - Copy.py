import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
import folium
import exifread
from PIL import Image
import io
import time
import threading
from pathlib import Path
from datetime import datetime

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class SurveillanceMapGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Surveillance Photo Map Generator")
        self.geometry("720x620")
        self.resizable(False, False)

        self.photo_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Photos")
        self.output_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Maps")
        self.status_var = ctk.StringVar(value="Select a folder and start...")
        self.progress_var = ctk.DoubleVar(value=0.0)

        self.processing = False

        self.build_ui()
        self.create_default_dirs()

    def create_default_dirs(self):
        os.makedirs(self.output_folder_var.get(), exist_ok=True)

    def build_ui(self):
        pad = 15

        ctk.CTkLabel(self, text="Surveillance Photo Map Generator", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 10))

        frame_folders = ctk.CTkFrame(self)
        frame_folders.pack(fill="x", padx=pad, pady=10)

        ctk.CTkLabel(frame_folders, text="Photos Folder:").grid(row=0, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.photo_folder_var, width=420).grid(row=0, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_photos).grid(row=0, column=2, padx=10)

        ctk.CTkLabel(frame_folders, text="Output Folder:").grid(row=1, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.output_folder_var, width=420).grid(row=1, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_output).grid(row=1, column=2, padx=10)

        self.status_label = ctk.CTkLabel(self, textvariable=self.status_var, font=ctk.CTkFont(size=12))
        self.status_label.pack(pady=15)

        self.progress = ctk.CTkProgressBar(self, width=650, height=20, mode="determinate", variable=self.progress_var)
        self.progress.pack(pady=5)

        self.start_btn = ctk.CTkButton(self, text="Generate Map + Static Image", width=280, height=50,
                                       font=ctk.CTkFont(size=16, weight="bold"), command=self.start_thread)
        self.start_btn.pack(pady=30)

    def browse_photos(self):
        path = filedialog.askdirectory(initialdir=self.photo_folder_var.get())
        if path:
            self.photo_folder_var.set(path)

    def browse_output(self):
        path = filedialog.askdirectory(initialdir=self.output_folder_var.get())
        if path:
            self.output_folder_var.set(path)

    def start_thread(self):
        if self.processing:
            messagebox.showinfo("Busy", "Already processing.")
            return

        self.processing = True
        self.start_btn.configure(state="disabled")
        self.status_var.set("Scanning photos for GPS data...")
        self.progress_var.set(0)

        thread = threading.Thread(target=self.process_map)
        thread.start()

    def process_map(self):
        indir = self.photo_folder_var.get()
        outdir = self.output_folder_var.get()
        os.makedirs(outdir, exist_ok=True)

        locations = []
        files = [f for f in os.listdir(indir) if f.lower().endswith(('.jpg', '.jpeg'))]
        total = len(files)

        if total == 0:
            self.after(0, lambda: self.update_status("No JPG/JPEG photos found.", "orange"))
            self.finish()
            return

        for i, filename in enumerate(files):
            filepath = os.path.join(indir, filename)
            try:
                with open(filepath, "rb") as f:
                    tags = exifread.process_file(f)

                timestamp = str(tags.get("EXIF DateTimeOriginal", "Unknown"))

                lat_ref = tags.get("GPS GPSLatitudeRef")
                lat = tags.get("GPS GPSLatitude")
                lon_ref = tags.get("GPS GPSLongitudeRef")
                lon = tags.get("GPS GPSLongitude")

                if lat and lon and lat_ref and lon_ref:
                    try:
                        # Debug output to console
                        print(f"DEBUG {filename}: Raw Lat = {lat.values!r}, Ref = {lat_ref.values}")
                        print(f"DEBUG {filename}: Raw Lon = {lon.values!r}, Ref = {lon_ref.values}")

                        lat_dec = self.gps_to_decimal(lat.values, lat_ref.values)
                        lon_dec = self.gps_to_decimal(lon.values, lon_ref.values)

                        photo_uri = Path(filepath).as_uri()  # Safe file:/// URI

                        locations.append({
                            "lat": lat_dec,
                            "lon": lon_dec,
                            "time": timestamp,
                            "photo": filename,
                            "photo_path": filepath,
                            "photo_uri": photo_uri
                        })

                        print(f"DEBUG {filename}: SUCCESS → Lat {lat_dec:.6f}, Lon {lon_dec:.6f}")

                    except Exception as gps_err:
                        print(f"GPS parsing failed for {filename}: {gps_err}")
                else:
                    print(f"DEBUG {filename}: No GPS tags found")

            except Exception as e:
                print(f"General error reading {filename}: {e}")

            # Update progress for every file
            self.after(0, lambda v=(i+1)/total, s=f"Scanned {i+1}/{total}: {filename}": self.update_progress(v, s))

        if not locations:
            msg = f"No GPS coordinates found in {total} photos.\n\n" \
                  "Tips:\n" \
                  "- Ensure photos were taken with GPS/location enabled.\n" \
                  "- Check a file with exiftool or online EXIF viewer.\n" \
                  "- Try a different folder or add sample geotagged images."
            self.after(0, lambda: self.update_status(msg, "orange"))
            self.after(0, lambda: messagebox.showwarning("No Locations", msg))
            self.finish()
            return

        # Create Folium map
        m = folium.Map(location=[locations[0]["lat"], locations[0]["lon"]], zoom_start=13, tiles="OpenStreetMap")

        for loc in locations:
            popup_html = f"""
            <b>Time:</b> {loc['time']}<br>
            <b>Photo:</b> {loc['photo']}<br>
            <img src="{loc['photo_uri']}" width="200" height="auto">
            """
            folium.Marker(
                [loc["lat"], loc["lon"]],
                popup=folium.Popup(popup_html, max_width=300)
            ).add_to(m)

        html_path = os.path.join(outdir, "surveillance_map.html")
        m.save(html_path)

        # Save static image (JPEG/PNG)
        try:
            img_data = m._to_png(8)  # delay for tiles
            img = Image.open(io.BytesIO(img_data))

            # Convert RGBA → RGB (remove alpha channel)
            if img.mode == 'RGBA':
                img = img.convert('RGB')

            static_path = os.path.join(outdir, f"surveillance_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg")
            img.save(static_path, "JPEG", quality=92, optimize=True)

            # Update GUI safely from main thread
            self.after(0, lambda: self.update_status(
                f"Map generated successfully!\nHTML: {html_path}\nStatic JPG: {static_path}",
                "green"
            ))

        except Exception as static_err:
            print(f"Static image save failed: {static_err}")
            # Safe GUI update (no after if mainloop might be dead)
            self.after(0, lambda: self.update_status(
                f"Interactive HTML saved: {html_path}\n(Static JPG failed: {static_err})",
                "orange"
            ))

        self.finish()

        # Save static image
        try:
            img_data = m._to_png(8)  # delay 8 sec for tiles to load
            img = Image.open(io.BytesIO(img_data))
            static_path = os.path.join(outdir, f"surveillance_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg")
            img.save(static_path, "JPEG", quality=92, optimize=True)
            self.after(0, lambda: self.update_status(f"Map saved:\nHTML: {html_path}\nStatic JPG: {static_path}", "green"))
        except Exception as e:
            print(f"Static image failed: {e}")
            self.after(0, lambda: self.update_status(f"Interactive HTML saved: {html_path}\n(Static image failed – check dependencies)", "orange"))

        self.finish()

    def gps_to_decimal(self, gps_data, ref):
        degrees = float(gps_data[0].num) / float(gps_data[0].den)
        minutes = float(gps_data[1].num) / float(gps_data[1].den) / 60.0
        seconds = float(gps_data[2].num) / float(gps_data[2].den) / 3600.0
        decimal = degrees + minutes + seconds
        if ref in ["S", "W"]:
            decimal = -decimal
        return decimal

    def update_progress(self, value, text):
        self.progress_var.set(value)
        self.status_var.set(text)

    def update_status(self, text, color="gray"):
        self.status_var.set(text)
        self.status_label.configure(text_color=color)

    def finish(self):
        self.processing = False
        self.start_btn.configure(state="normal")
        self.progress_var.set(1.0)
        messagebox.showinfo("Done", self.status_var.get())

if __name__ == "__main__":
    app = SurveillanceMapGUI()
    app.mainloop()