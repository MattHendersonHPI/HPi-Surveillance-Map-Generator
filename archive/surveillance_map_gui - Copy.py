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
from fpdf import FPDF, XPos, YPos

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

def gps_to_decimal(gps_data, ref):
    """Helper function to convert EXIF GPS tags to decimal degrees."""
    try:
        degrees = float(gps_data[0].num) / float(gps_data[0].den)
        minutes = float(gps_data[1].num) / float(gps_data[1].den) / 60.0
        seconds = float(gps_data[2].num) / float(gps_data[2].den) / 3600.0
        decimal = degrees + minutes + seconds
        if ref in ["S", "W"]:
            decimal = -decimal
        return decimal
    except:
        return None

class SurveillanceMapGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("HP Investigations | Surveillance GPS Photo Map Generator")
        self.geometry("800x800")
        
        # Determine the path to the logo dynamically
        self.base_path = os.path.dirname(os.path.abspath(__file__))
        self.logo_path = os.path.join(self.base_path, "assets", "logo.png")

        # Default Paths
        self.photo_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Photos")
        self.output_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Maps")
        self.status_var = ctk.StringVar(value="Select folder and start scanning...")
        self.progress_var = ctk.DoubleVar(value=0.0)

        self.processing = False
        self.locations = []          
        self.photo_vars = {}         
        
        self.build_ui()
        os.makedirs(self.output_folder_var.get(), exist_ok=True)

    def build_ui(self):
        # 1. Logo for GUI
        if os.path.exists(self.logo_path):
            try:
                logo_img = Image.open(self.logo_path)
                ctk_logo = ctk.CTkImage(light_image=logo_img, dark_image=logo_img, size=(100, 100))
                logo_label = ctk.CTkLabel(self, image=ctk_logo, text="")
                logo_label.pack(pady=(15, 0))
            except:
                pass

        # Header 1: Company Name
        ctk.CTkLabel(self, text="HP Investigations", 
                     font=ctk.CTkFont(size=24, weight="bold")).pack(pady=(10, 0))
        
        # Header 2: Program Description
        ctk.CTkLabel(self, text="Surveillance GPS Photo Map Generator", 
                     font=ctk.CTkFont(size=16)).pack(pady=(0, 5))

        # Folder Selection Frame
        frame = ctk.CTkFrame(self)
        frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(frame, text="Photos Folder:").grid(row=0, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(frame, textvariable=self.photo_folder_var, width=400).grid(row=0, column=1, padx=10, pady=5)
        ctk.CTkButton(frame, text="Browse", width=100, command=self.browse_photos).grid(row=0, column=2, padx=10)

        ctk.CTkLabel(frame, text="Output Folder:").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(frame, textvariable=self.output_folder_var, width=400).grid(row=1, column=1, padx=10, pady=5)
        ctk.CTkButton(frame, text="Browse", width=100, command=self.browse_output).grid(row=1, column=2, padx=10)

        # Status and Progress
        self.status_label = ctk.CTkLabel(self, textvariable=self.status_var)
        self.status_label.pack(pady=2)
        self.progress = ctk.CTkProgressBar(self, width=600, variable=self.progress_var)
        self.progress.pack(pady=5)

        # Action Buttons
        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(pady=5)
        self.scan_btn = ctk.CTkButton(btn_frame, text="Scan Folder", command=self.start_scan_thread)
        self.scan_btn.pack(side="left", padx=10)
        self.generate_btn = ctk.CTkButton(btn_frame, text="Generate Map & PDF", state="disabled", command=self.start_generate_thread)
        self.generate_btn.pack(side="left", padx=10)

        # Scrollable List
        self.scroll_frame = ctk.CTkScrollableFrame(self, width=700, height=300)
        self.scroll_frame.pack(pady=10, fill="both", expand=True)

    def browse_photos(self):
        p = filedialog.askdirectory()
        if p: self.photo_folder_var.set(p)

    def browse_output(self):
        p = filedialog.askdirectory()
        if p: self.output_folder_var.set(p)

    def update_status(self, text, color="white"):
        self.status_var.set(text)
        self.status_label.configure(text_color=color)

    def start_scan_thread(self):
        if self.processing: return
        self.processing = True
        self.scan_btn.configure(state="disabled")
        for w in self.scroll_frame.winfo_children(): w.destroy()
        self.locations.clear()
        self.photo_vars.clear()
        threading.Thread(target=self.scan_photos, daemon=True).start()

    def scan_photos(self):
        indir = self.photo_folder_var.get()
        try:
            files = [f for f in os.listdir(indir) if f.lower().endswith(('.jpg', '.jpeg'))]
        except Exception as e:
            err = str(e)
            self.after(0, lambda: self.update_status(f"Error: {err}", "red"))
            self.after(0, self.finish_processing)
            return

        for i, filename in enumerate(files):
            path = os.path.join(indir, filename)
            has_gps = False
            try:
                with open(path, 'rb') as f:
                    tags = exifread.process_file(f, details=False)
                lat = tags.get('GPS GPSLatitude')
                lon = tags.get('GPS GPSLongitude')
                if lat and lon:
                    lat_dec = gps_to_decimal(lat.values, tags.get('GPS GPSLatitudeRef').values)
                    lon_dec = gps_to_decimal(lon.values, tags.get('GPS GPSLongitudeRef').values)
                    self.locations.append({
                        "photo": filename, "photo_path": path, "lat": lat_dec, "lon": lon_dec,
                        "time": str(tags.get('EXIF DateTimeOriginal', 'N/A'))
                    })
                    has_gps = True
            except: pass
            self.after(0, lambda f=filename, g=has_gps: self.add_checkbox(f, g))
            self.after(0, lambda v=(i+1)/len(files): self.progress_var.set(v))

        self.after(0, lambda: self.update_status(f"Found {len(self.locations)} GPS photos.", "green"))
        self.after(0, self.finish_processing)

    def add_checkbox(self, filename, has_gps):
        var = ctk.BooleanVar(value=has_gps)
        self.photo_vars[filename] = var
        cb = ctk.CTkCheckBox(self.scroll_frame, text=filename, variable=var)
        cb.pack(anchor="w", padx=10, pady=2)
        if not has_gps: cb.configure(text_color="gray")

    def start_generate_thread(self):
        self.processing = True
        self.generate_btn.configure(state="disabled")
        threading.Thread(target=self.generate_outputs, daemon=True).start()

    def generate_outputs(self):
        selected = [l for l in self.locations if self.photo_vars[l["photo"]].get()]
        if not selected:
            self.after(0, lambda: self.update_status("Nothing selected", "red"))
            self.after(0, self.finish_processing)
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        outdir = self.output_folder_var.get()

        m = folium.Map(location=[selected[0]["lat"], selected[0]["lon"]], zoom_start=12)
        for loc in selected:
            try:
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                img.thumbnail((250, 250))
                buf = BytesIO()
                img.save(buf, format="JPEG")
                b64 = base64.b64encode(buf.getvalue()).decode()
                html = f'<b>{loc["photo"]}</b><br><img src="data:image/jpeg;base64,{b64}" width="200">'
                folium.Marker([loc["lat"], loc["lon"]], popup=html).add_to(m)
            except: pass

        html_path = os.path.join(outdir, f"map_{ts}.html")
        m.save(html_path)

        try:
            self.generate_pdf(selected, outdir, ts)
            webbrowser.open(html_path)
            self.after(0, lambda: self.update_status("Map and PDF Generated!", "green"))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: self.update_status(f"Error: {msg}", "red"))
        
        self.after(0, self.finish_processing)

    def generate_pdf(self, selected, outdir, timestamp):
        pdf = FPDF(orientation='P', unit='pt', format='Letter')
        pdf.add_page()
        
        # 1. Logo for PDF (Centered)
        if os.path.exists(self.logo_path):
            try:
                # x position: (Page 612 / 2) - (Logo 60 / 2) = 276
                pdf.image(self.logo_path, x=276, y=20, w=60)
                pdf.ln(60) 
            except:
                pdf.ln(20)
        else:
            pdf.ln(20)

        # 2. PDF Header
        pdf.set_font("Arial", "B", 18)
        pdf.cell(0, 25, "HP Investigations", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 20, "Surveillance GPS Photo Map Report", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        
        pdf.set_font("Arial", "", 10)
        pdf.cell(0, 15, f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(15)

        col_widths = [100, 150, 120, 140]
        margin_x = (612 - sum(col_widths)) / 2 
        row_height = 90
        thumb_box = 80 
        text_padding = 10 

        def draw_header():
            pdf.set_fill_color(230, 230, 230)
            pdf.set_font("Arial", "B", 11)
            pdf.set_x(margin_x)
            pdf.cell(col_widths[0], 25, "Thumbnail", border=1, align="C", fill=True)
            pdf.cell(col_widths[1], 25, "Filename", border=1, align="C", fill=True)
            pdf.cell(col_widths[2], 25, "Timestamp", border=1, align="C", fill=True)
            pdf.cell(col_widths[3], 25, "GPS Coordinates", border=1, align="C", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        draw_header()

        for loc in selected:
            if pdf.get_y() + row_height > 730:
                pdf.add_page()
                draw_header()

            row_top = pdf.get_y()
            
            # Row border structure
            pdf.set_xy(margin_x, row_top)
            pdf.cell(col_widths[0], row_height, "", border=1)
            pdf.cell(col_widths[1], row_height, "", border=1)
            pdf.cell(col_widths[2], row_height, "", border=1)
            pdf.cell(col_widths[3], row_height, "", border=1)

            # 1. Thumbnail
            try:
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                img.thumbnail((thumb_box, thumb_box), Image.Resampling.LANCZOS)
                w_px, h_px = img.size
                draw_w = thumb_box if (w_px/h_px) > 1 else thumb_box * (w_px/h_px)
                draw_h = thumb_box / (w_px/h_px) if (w_px/h_px) > 1 else thumb_box
                
                img_buf = BytesIO()
                img.save(img_buf, format="JPEG")
                img_buf.seek(0)
                pdf.image(img_buf, x=margin_x + (col_widths[0]-draw_w)/2, 
                          y=row_top + (row_height-draw_h)/2, w=draw_w, h=draw_h)
            except:
                pdf.set_xy(margin_x, row_top + 40)
                pdf.cell(col_widths[0], 10, "No Image", align="C")

            # 2. Filename (Top Aligned)
            pdf.set_xy(margin_x + col_widths[0], row_top + text_padding)
            pdf.set_font("Arial", "", 9)
            pdf.multi_cell(col_widths[1], 11, loc["photo"], border=0, align="L") 

            # 3. Time (Top Aligned)
            pdf.set_xy(margin_x + col_widths[0] + col_widths[1], row_top + text_padding)
            pdf.cell(col_widths[2], 11, loc["time"], border=0, align="C")

            # 4. GPS (Top Aligned & Linked)
            pdf.set_xy(margin_x + col_widths[0] + col_widths[1] + col_widths[2], row_top + text_padding)
            coords_text = f"{loc['lat']:.6f}, {loc['lon']:.6f}"
            maps_url = f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}"
            pdf.set_text_color(0, 0, 255)
            pdf.set_font("Arial", "U", 9)
            pdf.cell(col_widths[3], 11, coords_text, border=0, align="C", link=maps_url)
            
            # Move to next row
            pdf.set_text_color(0, 0, 0)
            pdf.set_font("Arial", "", 9)
            pdf.set_y(row_top + row_height)

        pdf.output(os.path.join(outdir, f"Report_{timestamp}.pdf"))

    def finish_processing(self):
        self.processing = False
        self.scan_btn.configure(state="normal")
        self.generate_btn.configure(state="normal")
        self.progress_var.set(1.0)

if __name__ == "__main__":
    app = SurveillanceMapGUI()
    app.mainloop()