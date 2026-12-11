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
        # Changed format from 'A4' to 'Letter' (8.5x11 inches / 612x792 points)
        pdf = FPDF(orientation='P', unit='pt', format='Letter')
        pdf.add_page()
        
        # --- Report Header ---
        pdf.set_font("Arial", "B", 16)
        pdf.cell(0, 20, "HPI Surveillance Report", ln=1, align="C")
        pdf.ln(10)

        pdf.set_font("Arial", "", 10)
        pdf.cell(0, 15, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", ln=1)
        pdf.cell(0, 15, f"Photos Mapped: {len(selected_locations)}", ln=1)
        pdf.ln(5)

        # --- Map Section ---
        # Adjusted map width for Letter margins (612 total pts - margins)
        pdf.image(static_path, x=40, y=pdf.get_y(), w=532)
        pdf.set_y(pdf.get_y() + 320) 
        pdf.ln(20)

        # --- Table Section ---
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 25, "Location Summary", ln=1)
        
        # Layout adjusted for 8.5" width (Approx 512 usable points between margins)
        col_widths = [80, 140, 110, 180] 
        margin_x = 50
        row_height = 85
        thumb_size = 75

        def draw_table_header(pdf):
            pdf.set_font("Arial", "B", 10)
            pdf.set_fill_color(240, 240, 240)
            pdf.set_x(margin_x)
            pdf.cell(col_widths[0], 20, "Thumbnail", border=1, align="C", fill=True)
            pdf.cell(col_widths[1], 20, "Photo Filename", border=1, align="C", fill=True)
            pdf.cell(col_widths[2], 20, "Time", border=1, align="C", fill=True)
            pdf.cell(col_widths[3], 20, "Coordinates (click)", border=1, ln=1, align="C", fill=True)

        draw_table_header(pdf)

        for loc in selected_locations:
            # Check for Page Break (Letter height is 792pt, break at 740pt)
            if pdf.get_y() + row_height > 740:
                pdf.add_page()
                draw_table_header(pdf)

            row_top = pdf.get_y()
            pdf.set_font("Arial", "", 9)

            # 1. Thumbnail Column
            pdf.set_xy(margin_x, row_top)
            pdf.cell(col_widths[0], row_height, "", border=1)
            try:
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                # Higher resolution thumbnailing
                img.thumbnail((thumb_size * 2, thumb_size * 2), Image.Resampling.LANCZOS)
                
                thumb_buffer = BytesIO()
                img.save(thumb_buffer, format="JPEG", quality=95)
                thumb_buffer.seek(0)
                
                img_x = margin_x + (col_widths[0] - thumb_size) / 2
                img_y = row_top + (row_height - thumb_size) / 2
                pdf.image(thumb_buffer, x=img_x, y=img_y, w=thumb_size)
            except Exception:
                pdf.set_xy(margin_x, row_top + (row_height/2) - 5)
                pdf.cell(col_widths[0], 10, "No Image", align="C")

            # 2. Filename Column (Uses Multi-cell to prevent overlapping)
            pdf.set_xy(margin_x + col_widths[0], row_top)
            # multi_cell automatically wraps long text within the column width 
            pdf.multi_cell(col_widths[1], row_height, loc["photo"], border=1, align="L")

            # 3. Time Column
            pdf.set_xy(margin_x + col_widths[0] + col_widths[1], row_top)
            pdf.cell(col_widths[2], row_height, loc["time"], border=1, align="C")

            # 4. Coordinates Column
            pdf.set_xy(margin_x + col_widths[0] + col_widths[1] + col_widths[2], row_top)
            coords_text = f"{loc['lat']:.6f}, {loc['lon']:.6f}"
            maps_url = f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}"
            
            pdf.set_text_color(0, 0, 255)
            pdf.set_font("Arial", "U", 9)
            pdf.cell(col_widths[3], row_height, coords_text, border=1, align="C", link=maps_url)
            
            # Reset for next row
            pdf.set_text_color(0, 0, 0)
            pdf.set_font("Arial", "", 9)
            pdf.set_y(row_top + row_height)

        pdf_path = os.path.join(outdir, f"hpi_surveillance_report_{timestamp}.pdf")
        pdf.output(pdf_path)

        self.after(0, lambda: messagebox.showinfo("PDF Saved", f"Letter-size report saved:\n{pdf_path}"))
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