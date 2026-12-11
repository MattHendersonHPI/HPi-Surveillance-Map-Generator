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

# Identifies this desktop app to the OpenStreetMap tile servers. A map saved as a
# local HTML file has no web Referer, and those servers answer with a blocked tile
# unless the request names the application.
OSM_APP_ID = "HPInvestigations-SurveillanceMap/1.0"


def osm_tile_layer():
    """OpenStreetMap tiles that stay within the volunteer tile usage policy."""
    create_tile = folium.JsCode(
        """
        function(coords, done) {
            var img = document.createElement('img');
            var url = this.getTileUrl(coords);
            img.alt = '';
            fetch(url, {
                headers: {"X-Requested-With": "%s"}
            }).then(function(response) {
                if (!response.ok) {
                    throw new Error("Tile request failed: " + response.status);
                }
                return response.blob();
            }).then(function(blob) {
                var objectUrl = URL.createObjectURL(blob);
                img.onload = function() {
                    URL.revokeObjectURL(objectUrl);
                    done(null, img);
                };
                img.onerror = function() {
                    URL.revokeObjectURL(objectUrl);
                    done(new Error("Tile image failed"), img);
                };
                img.src = objectUrl;
            }).catch(function(err) {
                done(err, img);
            });
            return img;
        }
        """
        % OSM_APP_ID
    )
    folium.TileLayer.include(create_tile=create_tile)
    return folium.TileLayer(tiles="OpenStreetMap")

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
        self.title("HPi Surveillance Map Generator")
        self.geometry("900x850") # Slightly wider to accommodate Notes
        
        self.base_path = os.path.dirname(os.path.abspath(__file__))
        self.logo_path = os.path.join(self.base_path, "assets", "logo.png")

        self.photo_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Photos")
        self.output_folder_var = ctk.StringVar(value=r"C:\Users\matth\Pictures\Surveillance_Maps")
        self.status_var = ctk.StringVar(value="Select folder and start scanning...")
        self.progress_var = ctk.DoubleVar(value=0.0)

        self.processing = False
        self.locations = []          
        self.photo_vars = {}         
        self.note_vars = {} # Dictionary to store Note entries for each photo
        
        self.build_ui()
        os.makedirs(self.output_folder_var.get(), exist_ok=True)

    def build_ui(self):
        if os.path.exists(self.logo_path):
            try:
                logo_img = Image.open(self.logo_path)
                ctk_logo = ctk.CTkImage(light_image=logo_img, dark_image=logo_img, size=(100, 100))
                ctk.CTkLabel(self, image=ctk_logo, text="").pack(pady=(15, 0))
            except: pass

        ctk.CTkLabel(self, text="HPi Surveillance Map Generator", font=ctk.CTkFont(size=24, weight="bold")).pack(pady=(10, 0))
        ctk.CTkLabel(self, text="Surveillance GPS Photo Map Generator", font=ctk.CTkFont(size=16)).pack(pady=(0, 5))

        frame = ctk.CTkFrame(self)
        frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(frame, text="Photos Folder:").grid(row=0, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(frame, textvariable=self.photo_folder_var, width=500).grid(row=0, column=1, padx=10, pady=5)
        ctk.CTkButton(frame, text="Browse", width=100, command=self.browse_photos).grid(row=0, column=2, padx=10)

        ctk.CTkLabel(frame, text="Output Folder:").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        ctk.CTkEntry(frame, textvariable=self.output_folder_var, width=500).grid(row=1, column=1, padx=10, pady=5)
        ctk.CTkButton(frame, text="Browse", width=100, command=self.browse_output).grid(row=1, column=2, padx=10)

        self.status_label = ctk.CTkLabel(self, textvariable=self.status_var)
        self.status_label.pack(pady=2)
        self.progress = ctk.CTkProgressBar(self, width=700, variable=self.progress_var)
        self.progress.pack(pady=5)

        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(pady=5)
        self.scan_btn = ctk.CTkButton(btn_frame, text="Scan Folder", command=self.start_scan_thread)
        self.scan_btn.pack(side="left", padx=10)
        self.generate_btn = ctk.CTkButton(btn_frame, text="Generate Map & PDF", state="disabled", command=self.start_generate_thread)
        self.generate_btn.pack(side="left", padx=10)

        # List Header for the scrollable area
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=30)
        ctk.CTkLabel(header_frame, text="Include", width=60).pack(side="left")
        ctk.CTkLabel(header_frame, text="Filename", width=250, anchor="w").pack(side="left", padx=20)
        ctk.CTkLabel(header_frame, text="Notes / Subject Activity").pack(side="left", padx=10)

        self.scroll_frame = ctk.CTkScrollableFrame(self, width=850, height=350)
        self.scroll_frame.pack(pady=5, fill="both", expand=True, padx=20)

    def browse_photos(self):
        p = filedialog.askdirectory(); self.photo_folder_var.set(p) if p else None

    def browse_output(self):
        p = filedialog.askdirectory(); self.output_folder_var.set(p) if p else None

    def start_scan_thread(self):
        self.processing = True
        self.scan_btn.configure(state="disabled")
        for w in self.scroll_frame.winfo_children(): w.destroy()
        self.locations.clear(); self.photo_vars.clear(); self.note_vars.clear()
        threading.Thread(target=self.scan_photos, daemon=True).start()

    def scan_photos(self):
        indir = self.photo_folder_var.get()
        try:
            files = [f for f in os.listdir(indir) if f.lower().endswith(('.jpg', '.jpeg'))]
        except Exception as e:
            self.after(0, lambda: self.update_status(f"Error: {str(e)}", "red"))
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
            self.after(0, lambda f=filename, g=has_gps: self.add_row(f, g))
            self.after(0, lambda v=(i+1)/len(files): self.progress_var.set(v))

        self.after(0, lambda: self.update_status(f"Found {len(self.locations)} GPS photos.", "green"))
        self.after(0, lambda: self.generate_btn.configure(state="normal"))
        self.processing = False

    def add_row(self, filename, has_gps):
        row = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        row.pack(fill="x", pady=2)
        
        var = ctk.BooleanVar(value=has_gps)
        self.photo_vars[filename] = var
        ctk.CTkCheckBox(row, text="", variable=var, width=40).pack(side="left")
        
        lbl = ctk.CTkLabel(row, text=filename, width=250, anchor="w")
        lbl.pack(side="left")
        if not has_gps: lbl.configure(text_color="gray")
        
        note_var = ctk.StringVar()
        self.note_vars[filename] = note_var
        ctk.CTkEntry(row, textvariable=note_var, width=450, placeholder_text="Enter activity notes...").pack(side="left", padx=10)

    def start_generate_thread(self):
        threading.Thread(target=self.generate_outputs, daemon=True).start()

    def generate_outputs(self):
        selected = [l for l in self.locations if self.photo_vars[l["photo"]].get()]
        if not selected:
            self.after(0, lambda: self.update_status("Nothing selected", "red"))
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        outdir = self.output_folder_var.get()
        
        # --- HTML Map with Photos AND Notes ---
        m = folium.Map(
            location=[selected[0]["lat"], selected[0]["lon"]],
            zoom_start=12,
            tiles=osm_tile_layer(),
        )
        
        for loc in selected:
            try:
                # Process image for the map popup
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                img.thumbnail((300, 300)) # Larger popup image
                
                buf = BytesIO()
                img.save(buf, format="JPEG")
                b64 = base64.b64encode(buf.getvalue()).decode()
                
                # Get the user note for this specific photo
                user_note = self.note_vars[loc["photo"]].get()
                note_html = f"<br><b>Notes:</b> {user_note}" if user_note else ""
                
                # Create HTML layout: Filename -> Photo -> Notes
                html_content = f"""
                <div style="font-family: Arial; width: 220px;">
                    <b>File:</b> {loc["photo"]}<br>
                    <img src="data:image/jpeg;base64,{b64}" width="200" style="margin-top:5px; border-radius:5px;">
                    {note_html}
                </div>
                """
                
                folium.Marker(
                    [loc["lat"], loc["lon"]], 
                    popup=folium.Popup(html_content, max_width=250)
                ).add_to(m)
            except Exception as e:
                print(f"Error adding marker {loc['photo']}: {e}")

        html_path = os.path.join(outdir, f"map_{ts}.html")
        m.save(html_path)

        # --- PDF Report ---
        try:
            self.generate_pdf(selected, outdir, ts)
            webbrowser.open(html_path) # Automatically open the map
            self.after(0, lambda: self.update_status("Map (with Photos) & PDF Generated!", "green"))
        except Exception as e:
            self.after(0, lambda: self.update_status(f"PDF Error: {str(e)}", "red"))

    def generate_pdf(self, selected, outdir, timestamp):
        pdf = FPDF(orientation='P', unit='pt', format='Letter')
        pdf.add_page()
        
        # Logo & Headers
        if os.path.exists(self.logo_path):
            pdf.image(self.logo_path, x=276, y=20, w=60)
            pdf.ln(60)
        
        pdf.set_font("Arial", "B", 18)
        pdf.cell(0, 25, "HPi Surveillance Map Generator", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 20, "Surveillance GPS Photo Map Report", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Arial", "", 10)
        pdf.cell(0, 15, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        
        # --- NEW SUMMARY SECTION ---
        pdf.ln(10)
        pdf.set_fill_color(245, 245, 245)
        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 20, "INVESTIGATION SUMMARY", border="B", new_x=XPos.LMARGIN, new_y=YPos.NEXT, fill=True)
        pdf.set_font("Arial", "", 10)
        pdf.ln(5)
        pdf.cell(0, 15, f"Total Photos Processed: {len(selected)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.cell(0, 15, f"Primary Location: {selected[0]['lat']:.4f}, {selected[0]['lon']:.4f}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(15)

        # Table Configuration (Adjusted for Notes column)
        # Total width = 560 (Fits nicely on 612pt Letter page with margins)
        col_widths = [80, 100, 100, 100, 180] 
        margin_x = (612 - sum(col_widths)) / 2 
        row_height = 95
        thumb_box = 75

        def draw_header():
            pdf.set_fill_color(230, 230, 230); pdf.set_font("Arial", "B", 9)
            pdf.set_x(margin_x)
            headers = ["Thumbnail", "Filename", "Timestamp", "GPS (Link)", "Notes"]
            for i, h in enumerate(headers):
                pdf.cell(col_widths[i], 20, h, border=1, align="C", fill=True)
            pdf.ln(20)

        draw_header()

        for loc in selected:
            if pdf.get_y() + row_height > 740:
                pdf.add_page(); draw_header()

            row_top = pdf.get_y()
            pdf.set_x(margin_x)
            
            # Draw Borders
            for w in col_widths: pdf.cell(w, row_height, "", border=1)
            
            # 1. Image
            try:
                img = Image.open(loc["photo_path"])
                img = ImageOps.exif_transpose(img)
                img.thumbnail((thumb_box, thumb_box))
                img_buf = BytesIO(); img.save(img_buf, format="JPEG")
                pdf.image(img_buf, x=margin_x + (col_widths[0]-img.width*thumb_box/max(img.size))/2, 
                          y=row_top + (row_height-img.height*thumb_box/max(img.size))/2, w=img.width*thumb_box/max(img.size))
            except: pass

            # 2. Filename
            pdf.set_xy(margin_x + col_widths[0], row_top + 10)
            pdf.set_font("Arial", "", 8)
            pdf.multi_cell(col_widths[1], 10, loc["photo"], border=0, align="L")

            # 3. Time
            pdf.set_xy(margin_x + sum(col_widths[:2]), row_top + 10)
            pdf.multi_cell(col_widths[2], 10, loc["time"], border=0, align="C")

            # 4. GPS
            pdf.set_xy(margin_x + sum(col_widths[:3]), row_top + 10)
            pdf.set_text_color(0, 0, 255); pdf.set_font("Arial", "U", 8)
            coords = f"{loc['lat']:.5f}\n{loc['lon']:.5f}"
            pdf.multi_cell(col_widths[3], 10, coords, border=0, align="C", 
                           link=f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}")

            # 5. Notes (The new column)
            pdf.set_xy(margin_x + sum(col_widths[:4]), row_top + 10)
            pdf.set_text_color(0, 0, 0); pdf.set_font("Arial", "", 8)
            user_note = self.note_vars[loc['photo']].get()
            pdf.multi_cell(col_widths[4], 10, user_note if user_note else "No notes provided.", border=0, align="L")

            pdf.set_y(row_top + row_height)

        pdf.output(os.path.join(outdir, f"Report_{timestamp}.pdf"))

    def update_status(self, text, color="white"):
        self.status_var.set(text); self.status_label.configure(text_color=color)

if __name__ == "__main__":
    SurveillanceMapGUI().mainloop()