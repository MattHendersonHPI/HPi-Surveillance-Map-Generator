import os
import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk
import folium
import exifread
from PIL import Image, ImageOps
import io
import time
import threading
from pathlib import Path
from datetime import datetime
import base64
from io import BytesIO
import webbrowser
from fpdf import FPDF

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class SurveillanceMapGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Surveillance Photo Map Generator")
        self.geometry("800x700")
        self.resizable(True, True)

        self.photo_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Photos")
        self.output_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Maps")
        self.status_var = ctk.StringVar(value="Select folder and start scanning...")
        self.progress_var = ctk.DoubleVar(value=0.0)

        self.processing = False
        self.all_files = []          # list of filenames
        self.locations = []          # parsed GPS data
        self.photo_vars = {}         # dict of BooleanVar for checkboxes
        self.photo_list_frame = None

        self.build_ui()
        self.create_default_dirs()

    def create_default_dirs(self):
        os.makedirs(self.output_folder_var.get(), exist_ok=True)

    def build_ui(self):
        pad = 15

        # Header
        ctk.CTkLabel(self, text="Surveillance Photo Map Generator", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 10))

        # Folders
        frame_folders = ctk.CTkFrame(self)
        frame_folders.pack(fill="x", padx=pad, pady=10)

        ctk.CTkLabel(frame_folders, text="Photos Folder:").grid(row=0, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.photo_folder_var, width=450).grid(row=0, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_photos).grid(row=0, column=2, padx=10)

        ctk.CTkLabel(frame_folders, text="Output Folder:").grid(row=1, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.output_folder_var, width=450).grid(row=1, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_output).grid(row=1, column=2, padx=10)

        # Status & Progress
        self.status_label = ctk.CTkLabel(self, textvariable=self.status_var, font=ctk.CTkFont(size=12))
        self.status_label.pack(pady=10)

        self.progress = ctk.CTkProgressBar(self, width=700, height=20, mode="determinate", variable=self.progress_var)
        self.progress.pack(pady=5)

        # Start / Generate buttons
        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(pady=10)

        self.scan_btn = ctk.CTkButton(btn_frame, text="Scan Folder for GPS Photos", width=250, command=self.start_scan_thread)
        self.scan_btn.pack(side="left", padx=10)

        self.generate_btn = ctk.CTkButton(btn_frame, text="Generate Map from Selected", width=250, state="disabled", command=self.start_generate_thread)
        self.generate_btn.pack(side="left", padx=10)

        # Photo selection list (scrollable)
        self.photo_list_frame = ctk.CTkScrollableFrame(self, width=700, height=300)
        self.photo_list_frame.pack(pady=10, fill="both", expand=True)

        self.select_all_btn = ctk.CTkButton(self, text="Select All", width=120, command=self.select_all)
        self.select_all_btn.pack(side="left", padx=10, pady=5)

        self.deselect_all_btn = ctk.CTkButton(self, text="Deselect All", width=120, command=self.deselect_all)
        self.deselect_all_btn.pack(side="left", padx=10, pady=5)

    def browse_photos(self):
        path = filedialog.askdirectory(initialdir=self.photo_folder_var.get())
        if path:
            self.photo_folder_var.set(path)

    def browse_output(self):
        path = filedialog.askdirectory(initialdir=self.output_folder_var.get())
        if path:
            self.output_folder_var.set(path)

    def start_scan_thread(self):
        if self.processing:
            return
        self.processing = True
        self.scan_btn.configure(state="disabled")
        self.generate_btn.configure(state="disabled")
        self.status_var.set("Scanning photos...")
        self.progress_var.set(0)

        # Clear previous list
        for widget in self.photo_list_frame.winfo_children():
            widget.destroy()
        self.photo_vars.clear()
        self.locations.clear()
        self.all_files.clear()

        thread = threading.Thread(target=self.scan_photos)
        thread.start()

    def scan_photos(self):
        indir = self.photo_folder_var.get()
        files = [f for f in os.listdir(indir) if f.lower().endswith(('.jpg', '.jpeg'))]
        total = len(files)

        if total == 0:
            self.after(0, lambda: self.update_status("No JPG/JPEG photos found.", "orange"))
            self.finish_scan()
            return

        gps_count = 0
        for i, filename in enumerate(files):
            filepath = os.path.join(indir, filename)
            has_gps = False
            try:
                with open(filepath, "rb") as f:
                    tags = exifread.process_file(f)

                lat = tags.get("GPS GPSLatitude")
                lon = tags.get("GPS GPSLongitude")
                lat_ref = tags.get("GPS GPSLatitudeRef")
                lon_ref = tags.get("GPS GPSLongitudeRef")

                if lat and lon and lat_ref and lon_ref:
                    lat_dec = self.gps_to_decimal(lat.values, lat_ref.values)
                    lon_dec = self.gps_to_decimal(lon.values, lon_ref.values)
                    timestamp = str(tags.get("EXIF DateTimeOriginal", "Unknown"))

                    self.locations.append({
                        "lat": lat_dec,
                        "lon": lon_dec,
                        "time": timestamp,
                        "photo": filename,
                        "photo_path": filepath,
                        "photo_uri": Path(filepath).as_uri()
                    })
                    gps_count += 1
                    has_gps = True

            except Exception as e:
                print(f"Error scanning {filename}: {e}")

            # Add checkbox to list
            self.after(0, lambda fn=filename, hg=has_gps: self.add_photo_checkbox(fn, hg))

            self.after(0, lambda v=(i+1)/total, s=f"Scanned {i+1}/{total}: {filename}": self.update_progress(v, s))

        msg = f"Scan complete: {gps_count}/{total} photos have GPS data."
        self.after(0, lambda: self.update_status(msg, "green" if gps_count > 0 else "orange"))
        self.after(0, self.finish_scan)

    def add_photo_checkbox(self, filename, has_gps):
        var = ctk.BooleanVar(value=has_gps)  # pre-check if has GPS
        self.photo_vars[filename] = var

        row = ctk.CTkFrame(self.photo_list_frame)
        row.pack(fill="x", pady=2)

        ctk.CTkCheckBox(row, text=filename, variable=var, text_color="green" if has_gps else "gray").pack(side="left")
        ctk.CTkLabel(row, text="GPS" if has_gps else "No GPS", text_color="green" if has_gps else "red", width=80).pack(side="right")

    def select_all(self):
        for var in self.photo_vars.values():
            var.set(True)

    def deselect_all(self):
        for var in self.photo_vars.values():
            var.set(False)

    def finish_scan(self):
        self.processing = False
        self.scan_btn.configure(state="normal")
        self.generate_btn.configure(state="normal" if any(v.get() for v in self.photo_vars.values()) else "disabled")
        self.progress_var.set(1.0)

    def start_generate_thread(self):
        if self.processing:
            return
        self.processing = True
        self.generate_btn.configure(state="disabled")
        self.scan_btn.configure(state="disabled")
        self.status_var.set("Generating map from selected photos...")
        self.progress_var.set(0)

        thread = threading.Thread(target=self.generate_map)
        thread.start()

    def generate_map(self):
        outdir = self.output_folder_var.get()
        selected_locations = [loc for loc in self.locations
                              if self.photo_vars.get(loc["photo"], ctk.BooleanVar(value=False)).get()]

        if not selected_locations:
            self.after(0, lambda: self.update_status("No photos selected.", "orange"))
            self.finish()
            return

        # Center map on average location (better for statewide Virginia spread)
        avg_lat = sum(loc["lat"] for loc in selected_locations) / len(selected_locations)
        avg_lon = sum(loc["lon"] for loc in selected_locations) / len(selected_locations)
        m = folium.Map(location=[avg_lat, avg_lon], zoom_start=7, tiles="OpenStreetMap")  # zoom 7–8 good for Virginia

        # Add markers with embedded base64 thumbnails
        for loc in selected_locations:
            try:
                # Create small thumbnail + base64
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)  # Fix orientation for vertical photos
                img.thumbnail((200, 200))
                buffered = BytesIO()
                img.save(buffered, format="JPEG", quality=75)
                img_base64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

                popup_html = f"""
                <b>Time:</b> {loc['time']}<br>
                <b>Photo:</b> {loc['photo']}<br>
                <img src="data:image/jpeg;base64,{img_base64}" width="200" height="auto">
                """
            except Exception as e:
                print(f"Thumbnail failed for {loc['photo']}: {e}")
                popup_html = f"""
                <b>Time:</b> {loc['time']}<br>
                <b>Photo:</b> {loc['photo']}<br>
                <i>(Thumbnail not available)</i>
                """

            folium.Marker(
                [loc["lat"], loc["lon"]],
                popup=folium.Popup(popup_html, max_width=300)
            ).add_to(m)

        # Save interactive HTML
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        html_path = os.path.join(outdir, f"surveillance_map_{timestamp}.html")
        m.save(html_path)

        # Generate static image (user can choose size later – here default large)
        try:
            img_data = m._to_png(delay=10)  # longer delay for full render
            static_img = Image.open(io.BytesIO(img_data))
            if static_img.mode == 'RGBA':
                static_img = static_img.convert('RGB')

            static_path = os.path.join(outdir, f"surveillance_map_static_{timestamp}.jpg")
            static_img.save(static_path, "JPEG", quality=92, optimize=True)

            # Auto-open HTML in browser for preview
            html_uri = html_path.replace('\\', '/')
            webbrowser.open(f"file:///{html_uri}")

            # Show preview message + PDF option
            self.after(0, lambda: self.update_status(
                f"Preview ready!\nHTML opened in browser.\nStatic JPG: {static_path}\n\nNext: Generate PDF?",
                "green"
            ))

            # Safe PDF prompt
            def on_pdf_choice():
                if messagebox.askyesno(
                    "Generate PDF?",
                    "Would you like to create a printable PDF report now?\n(Uses the static map + summary table)"
                ):
                    self.generate_pdf(static_path, selected_locations, outdir, timestamp)

            self.after(0, on_pdf_choice)

        except Exception as e:
            print(f"Map generation issue: {e}")
            self.after(0, lambda: self.update_status(f"HTML saved: {html_path}\n(Static preview failed)", "orange"))

        self.finish()

# Standalone function for GPS conversion (moved outside class to avoid any self issues)
def gps_to_decimal(gps_data, ref):
    degrees = float(gps_data[0].num) / float(gps_data[0].den)
    minutes = float(gps_data[1].num) / float(gps_data[1].den) / 60.0
    seconds = float(gps_data[2].num) / float(gps_data[2].den) / 3600.0
    decimal = degrees + minutes + seconds
    if ref in ["S", "W"]:
        decimal = -decimal
    return decimal

class SurveillanceMapGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Surveillance Photo Map Generator")
        self.geometry("800x700")
        self.resizable(True, True)

        self.photo_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Photos")
        self.output_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Maps")
        self.status_var = ctk.StringVar(value="Select folder and start scanning...")
        self.progress_var = ctk.DoubleVar(value=0.0)

        self.processing = False
        self.all_files = []          # list of filenames
        self.locations = []          # parsed GPS data
        self.photo_vars = {}         # dict of BooleanVar for checkboxes
        self.photo_list_frame = None

        self.build_ui()
        self.create_default_dirs()

    def create_default_dirs(self):
        os.makedirs(self.output_folder_var.get(), exist_ok=True)

    def build_ui(self):
        pad = 15

        # Header
        ctk.CTkLabel(self, text="Surveillance Photo Map Generator", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 10))

        # Folders
        frame_folders = ctk.CTkFrame(self)
        frame_folders.pack(fill="x", padx=pad, pady=10)

        ctk.CTkLabel(frame_folders, text="Photos Folder:").grid(row=0, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.photo_folder_var, width=450).grid(row=0, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_photos).grid(row=0, column=2, padx=10)

        ctk.CTkLabel(frame_folders, text="Output Folder:").grid(row=1, column=0, sticky="w", padx=10, pady=8)
        ctk.CTkEntry(frame_folders, textvariable=self.output_folder_var, width=450).grid(row=1, column=1, padx=10, pady=8)
        ctk.CTkButton(frame_folders, text="Browse", width=100, command=self.browse_output).grid(row=1, column=2, padx=10)

        # Status & Progress
        self.status_label = ctk.CTkLabel(self, textvariable=self.status_var, font=ctk.CTkFont(size=12))
        self.status_label.pack(pady=10)

        self.progress = ctk.CTkProgressBar(self, width=700, height=20, mode="determinate", variable=self.progress_var)
        self.progress.pack(pady=5)

        # Start / Generate buttons
        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(pady=10)

        self.scan_btn = ctk.CTkButton(btn_frame, text="Scan Folder for GPS Photos", width=250, command=self.start_scan_thread)
        self.scan_btn.pack(side="left", padx=10)

        self.generate_btn = ctk.CTkButton(btn_frame, text="Generate Map from Selected", width=250, state="disabled", command=self.start_generate_thread)
        self.generate_btn.pack(side="left", padx=10)

        # Photo selection list (scrollable)
        self.photo_list_frame = ctk.CTkScrollableFrame(self, width=700, height=300)
        self.photo_list_frame.pack(pady=10, fill="both", expand=True)

        self.select_all_btn = ctk.CTkButton(self, text="Select All", width=120, command=self.select_all)
        self.select_all_btn.pack(side="left", padx=10, pady=5)

        self.deselect_all_btn = ctk.CTkButton(self, text="Deselect All", width=120, command=self.deselect_all)
        self.deselect_all_btn.pack(side="left", padx=10, pady=5)

    def browse_photos(self):
        path = filedialog.askdirectory(initialdir=self.photo_folder_var.get())
        if path:
            self.photo_folder_var.set(path)

    def browse_output(self):
        path = filedialog.askdirectory(initialdir=self.output_folder_var.get())
        if path:
            self.output_folder_var.set(path)

    def start_scan_thread(self):
        if self.processing:
            return
        self.processing = True
        self.scan_btn.configure(state="disabled")
        self.generate_btn.configure(state="disabled")
        self.status_var.set("Scanning photos...")
        self.progress_var.set(0)

        # Clear previous list
        for widget in self.photo_list_frame.winfo_children():
            widget.destroy()
        self.photo_vars.clear()
        self.locations.clear()
        self.all_files.clear()

        thread = threading.Thread(target=self.scan_photos)
        thread.start()

    def scan_photos(self):
        indir = self.photo_folder_var.get()
        files = [f for f in os.listdir(indir) if f.lower().endswith(('.jpg', '.jpeg'))]
        total = len(files)

        if total == 0:
            self.after(0, lambda: self.update_status("No JPG/JPEG photos found.", "orange"))
            self.finish_scan()
            return

        gps_count = 0
        for i, filename in enumerate(files):
            filepath = os.path.join(indir, filename)
            has_gps = False
            try:
                with open(filepath, "rb") as f:
                    tags = exifread.process_file(f)

                lat = tags.get("GPS GPSLatitude")
                lon = tags.get("GPS GPSLongitude")
                lat_ref = tags.get("GPS GPSLatitudeRef")
                lon_ref = tags.get("GPS GPSLongitudeRef")

                if lat and lon and lat_ref and lon_ref:
                    lat_dec = gps_to_decimal(lat.values, lat_ref.values)
                    lon_dec = gps_to_decimal(lon.values, lon_ref.values)
                    timestamp = str(tags.get("EXIF DateTimeOriginal", "Unknown"))

                    self.locations.append({
                        "lat": lat_dec,
                        "lon": lon_dec,
                        "time": timestamp,
                        "photo": filename,
                        "photo_path": filepath,
                        "photo_uri": Path(filepath).as_uri()
                    })
                    gps_count += 1
                    has_gps = True

            except Exception as e:
                print(f"Error scanning {filename}: {e}")

            # Add checkbox to list
            self.after(0, lambda fn=filename, hg=has_gps: self.add_photo_checkbox(fn, hg))

            self.after(0, lambda v=(i+1)/total, s=f"Scanned {i+1}/{total}: {filename}": self.update_progress(v, s))

        msg = f"Scan complete: {gps_count}/{total} photos have GPS data."
        self.after(0, lambda: self.update_status(msg, "green" if gps_count > 0 else "orange"))
        self.after(0, self.finish_scan)

    def add_photo_checkbox(self, filename, has_gps):
        var = ctk.BooleanVar(value=has_gps)  # pre-check if has GPS
        self.photo_vars[filename] = var

        row = ctk.CTkFrame(self.photo_list_frame)
        row.pack(fill="x", pady=2)

        ctk.CTkCheckBox(row, text=filename, variable=var, text_color="green" if has_gps else "gray").pack(side="left")
        ctk.CTkLabel(row, text="GPS" if has_gps else "No GPS", text_color="green" if has_gps else "red", width=80).pack(side="right")

    def select_all(self):
        for var in self.photo_vars.values():
            var.set(True)

    def deselect_all(self):
        for var in self.photo_vars.values():
            var.set(False)

    def finish_scan(self):
        self.processing = False
        self.scan_btn.configure(state="normal")
        self.generate_btn.configure(state="normal" if any(v.get() for v in self.photo_vars.values()) else "disabled")
        self.progress_var.set(1.0)

    def start_generate_thread(self):
        if self.processing:
            return
        self.processing = True
        self.generate_btn.configure(state="disabled")
        self.scan_btn.configure(state="disabled")
        self.status_var.set("Generating map from selected photos...")
        self.progress_var.set(0)

        thread = threading.Thread(target=self.generate_map)
        thread.start()

    def generate_map(self):
        outdir = self.output_folder_var.get()
        selected_locations = [loc for loc in self.locations
                              if self.photo_vars.get(loc["photo"], ctk.BooleanVar(value=False)).get()]

        if not selected_locations:
            self.after(0, lambda: self.update_status("No photos selected.", "orange"))
            self.finish()
            return

        # Center map on average location (better for statewide Virginia spread)
        avg_lat = sum(loc["lat"] for loc in selected_locations) / len(selected_locations)
        avg_lon = sum(loc["lon"] for loc in selected_locations) / len(selected_locations)
        m = folium.Map(location=[avg_lat, avg_lon], zoom_start=7, tiles="OpenStreetMap")  # zoom 7–8 good for Virginia

        # Add markers with embedded base64 thumbnails
        for loc in selected_locations:
            try:
                # Create small thumbnail + base64
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)  # Fix orientation for vertical photos
                img.thumbnail((200, 200))
                buffered = BytesIO()
                img.save(buffered, format="JPEG", quality=75)
                img_base64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

                popup_html = f"""
                <b>Time:</b> {loc['time']}<br>
                <b>Photo:</b> {loc['photo']}<br>
                <img src="data:image/jpeg;base64,{img_base64}" width="200" height="auto">
                """
            except Exception as e:
                print(f"Thumbnail failed for {loc['photo']}: {e}")
                popup_html = f"""
                <b>Time:</b> {loc['time']}<br>
                <b>Photo:</b> {loc['photo']}<br>
                <i>(Thumbnail not available)</i>
                """

            folium.Marker(
                [loc["lat"], loc["lon"]],
                popup=folium.Popup(popup_html, max_width=300)
            ).add_to(m)

        # Save interactive HTML
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        html_path = os.path.join(outdir, f"surveillance_map_{timestamp}.html")
        m.save(html_path)

        # Generate static image (user can choose size later – here default large)
        try:
            img_data = m._to_png(delay=10)  # longer delay for full render
            static_img = Image.open(io.BytesIO(img_data))
            if static_img.mode == 'RGBA':
                static_img = static_img.convert('RGB')

            static_path = os.path.join(outdir, f"surveillance_map_static_{timestamp}.jpg")
            static_img.save(static_path, "JPEG", quality=92, optimize=True)

            # Auto-open HTML in browser for preview
            html_uri = html_path.replace('\\', '/')
            webbrowser.open(f"file:///{html_uri}")

            # Show preview message + PDF option
            self.after(0, lambda: self.update_status(
                f"Preview ready!\nHTML opened in browser.\nStatic JPG: {static_path}\n\nNext: Generate PDF?",
                "green"
            ))

            # Safe PDF prompt
            def on_pdf_choice():
                if messagebox.askyesno(
                    "Generate PDF?",
                    "Would you like to create a printable PDF report now?\n(Uses the static map + summary table)"
                ):
                    self.generate_pdf(static_path, selected_locations, outdir, timestamp)

            self.after(0, on_pdf_choice)

        except Exception as e:
            print(f"Map generation issue: {e}")
            self.after(0, lambda: self.update_status(f"HTML saved: {html_path}\n(Static preview failed)", "orange"))

        self.finish()

    def generate_pdf(self, static_path, selected_locations, outdir, timestamp):
        pdf = FPDF(orientation='P', unit='pt', format='A4')
        pdf.add_page()
        pdf.set_font("Arial", "B", 16)
        pdf.cell(0, 20, "HPI Surveillance Report", ln=1, align="C")
        pdf.ln(15)

        pdf.set_font("Arial", "", 12)
        pdf.cell(0, 15, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", ln=1)
        pdf.cell(0, 15, f"Photos Mapped: {len(selected_locations)}", ln=1)
        pdf.ln(10)

        # Static map (larger for better detail)
        pdf.image(static_path, x=30, y=pdf.get_y(), w=540)
        pdf.ln(320)  # space after map

        # Summary table
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 20, "Location Summary", ln=1)
        pdf.ln(10)

        pdf.set_font("Arial", "", 10)

        # Header row
        pdf.cell(80, 12, "Thumbnail", border=1)
        pdf.cell(140, 12, "Photo Filename", border=1)
        pdf.cell(100, 12, "Time", border=1)
        pdf.cell(170, 12, "Coordinates (click)", border=1, ln=1)

        # Fixed row height for perfect alignment
        row_height = 70  # fits 60x60 thumbnail + text

        for loc in selected_locations:
            current_y = pdf.get_y()

            # Thumbnail frame (empty cell first)
            pdf.cell(80, row_height, "", border=1)

            # Center thumbnail inside the frame
            try:
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                img.thumbnail((60, 60))  # higher res for sharpness
                thumb_buffer = BytesIO()
                img.save(thumb_buffer, format="PNG")  # PNG for crisp edges
                thumb_buffer.seek(0)
                thumb_x = 10 + (80 - 60) / 2  # horizontal centering
                thumb_y = current_y + (row_height - 60) / 2  # vertical centering
                pdf.image(thumb_buffer, x=thumb_x, y=thumb_y, w=60, h=60)
            except Exception as e:
                print(f"PDF thumbnail failed for {loc['photo']}: {e}")
                pdf.set_xy(10, current_y + row_height / 2 - 6)
                pdf.cell(80, 12, "(No thumb)", align="C")

            # Reset Y for text columns
            pdf.set_y(current_y)

            # Photo name (truncate to fit)
            photo_text = loc["photo"][:60] + ("..." if len(loc["photo"]) > 60 else "")
            pdf.set_x(90)  # after thumbnail column
            pdf.cell(140, row_height, photo_text, border=1, align="L")

            # Time column
            pdf.set_x(230)
            pdf.cell(100, row_height, loc["time"][:19], border=1, align="C")

            # Coordinates with hyperlink
            coords_text = f"{loc['lat']:.6f}, {loc['lon']:.6f}"
            maps_url = f"https://www.google.com/maps/search/?api=1&query={loc['lat']},{loc['lon']}"
            pdf.set_x(330)
            pdf.set_text_color(0, 0, 255)
            pdf.set_font("Arial", "U", 10)
            pdf.cell(170, row_height, coords_text, border=1, align="C", link=maps_url)
            pdf.set_text_color(0, 0, 0)
            pdf.set_font("Arial", "", 10)

            # Advance to next row
            pdf.ln(row_height)

        pdf_path = os.path.join(outdir, f"hpi_surveillance_report_{timestamp}.pdf")
        pdf.output(pdf_path)

        self.after(0, lambda: messagebox.showinfo("PDF Saved", f"PDF with aligned thumbnails saved:\n{pdf_path}"))
        self.after(0, lambda: self.update_status(f"PDF ready: {pdf_path}", "green"))
        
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
        self.scan_btn.configure(state="normal")
        self.generate_btn.configure(state="normal")
        self.progress_var.set(1.0)
        messagebox.showinfo("Done", self.status_var.get())

if __name__ == "__main__":
    app = SurveillanceMapGUI()
    app.mainloop()