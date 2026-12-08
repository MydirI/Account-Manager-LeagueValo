import customtkinter as tk
from opgg.opgg import OPGG
import requests
import PIL
from PIL import Image, ImageEnhance, ImageTk, ImageDraw
from script import script_launch
from CTkToolTip import *
import tkinter as ttk
import threading
from io import BytesIO
import pywinstyles
from tkinter import Frame
from opgg.params import Region
from utils.image_utils import download_image
from utils.cache_manager import CacheManager
from utils.profile_manager import ProfileManager
from cachetools import cached, LRUCache
import time
from utils.data_manager import DataManager
import os
import threading


class main_window:
    # Carousel geometry: key points by distance from the center slot.
    # (distance, icon size, x offset from center, brightness)
    CAROUSEL_POINTS = [
        (0, 100, 0, 1.0),
        (1, 72, 130, 0.55),
        (2, 52, 225, 0.3),
        (3, 36, 300, 0.1),
    ]
    CAROUSEL_W = 600
    CAROUSEL_H = 165
    ICON_CY = 58  # vertical center of the icons inside the carousel frame
    ICON_AREA_H = 114  # height of the drawn icon strip (labels go below)
    ANIM_DURATION = 0.28  # seconds per carousel move

    def __init__(self) -> None:
        self.root = tk.CTk()
        image = PIL.Image.open("assets\\background.jpg")
        self.root.configure(fg_color='#010A13')
        background_image = tk.CTkImage(image, size=(800, 500))
        bg_lbl = tk.CTkLabel(self.root, text="", image=background_image)
        bg_lbl.place(x=0, y=0)
        pywinstyles.set_opacity(bg_lbl, value=0.65, color="#010A13")
        self.root.focus_force()
        self.root.title("Riot account manager")
        tk.set_appearance_mode("Dark")

        self.root.geometry('800x500')
        self.root.resizable(0, 0)

        image_riot = PIL.Image.open("assets\\Riot_Manager_white.png")
        riot_logo = tk.CTkImage(image_riot, size=(220, 100))
        riot_lbl = tk.CTkLabel(self.root, text="", image=riot_logo, bg_color="#000001")
        riot_lbl.place(x=50, y=50)
        pywinstyles.set_opacity(riot_lbl, value=0.75, color="#000001")

        self.frame_profile = tk.CTkFrame(self.root, width=self.CAROUSEL_W, height=self.CAROUSEL_H,
                                         fg_color="#000001", bg_color="#000001", corner_radius=0)
        self.frame_profile.place(x=100, y=180)
        pywinstyles.set_opacity(self.frame_profile, value=0.75, color="#000001")

        add_icon = PIL.Image.open("assets\\add_icon.png")
        add_icon_tk = tk.CTkImage(dark_image=add_icon, size=(100, 100))
        self.button_add = tk.CTkButton(self.root,
                                       corner_radius=5,
                                       text="",
                                       image=add_icon_tk,fg_color="#000001",
                                       hover_color="#160936" ,
                                       height=100,
                                       width=100,
                                       command=self.add_new_account)
        self.button_add.place(x=347, y=355)
        pywinstyles.set_opacity(self.button_add, value=0.5, color="#000001")

        arrow_font = tk.CTkFont(size=30, weight="bold")
        self.prev_button = tk.CTkButton(self.root, text="‹", font=arrow_font, width=40, height=110,
                                        fg_color="#311662", hover_color="#4a2391", bg_color="#000001",
                                        command=self.show_previous_profiles, corner_radius=8)
        self.prev_button.place(x=55, y=187)
        pywinstyles.set_opacity(self.prev_button, value=0.45, color="#000001")

        self.next_button = tk.CTkButton(self.root, text="›", font=arrow_font, width=40, height=110,
                                        fg_color="#311662", hover_color="#4a2391", bg_color="#000001",
                                        command=self.show_next_profiles, corner_radius=8)
        self.next_button.place(x=705, y=187)
        pywinstyles.set_opacity(self.next_button, value=0.45, color="#000001")

        games_list = ["League of legends", "Valorant"]
        self.choose_game_button = tk.CTkComboBox(self.root, values=games_list, border_color="#000001", corner_radius=5)
        self.choose_game_button.place(x=650, y=450)
        pywinstyles.set_opacity(self.choose_game_button, value=0.5, color="#000001")

        # Navigation: mouse wheel anywhere, arrow keys, Enter launches the centered account
        self.root.bind("<MouseWheel>", lambda e: self.step(-1 if e.delta > 0 else 1))
        self.root.bind("<Left>", lambda e: self.step(-1))
        self.root.bind("<Right>", lambda e: self.step(1))
        self.root.bind("<Return>", lambda e: self.launch_center())

        self.pos = 0.0      # animated (fractional) carousel position
        self.target = 0     # position we are animating to (unbounded, wraps modulo n)
        self.animating = False
        self.anim_from = 0.0
        self.anim_start = 0.0
        self.items = []
        self.cache_manager = CacheManager()
        self.cache = self.cache_manager.load_cache()
        self.profile_manager = ProfileManager()
        self.profiles = self.profile_manager.get_all()
        self.data_manager = DataManager()
        self.profile_buttons_dict = {}
        self.profile_tooltips_dict = {}
        self.load_all()


    def load_all(self):
        self.profiles = self.profile_manager.get_all()
        self.display_profiles()

    # ---------- carousel construction ----------

    @staticmethod
    def _prepare_image(pil_image):
        return pil_image.convert("RGB").resize((200, 200), PIL.Image.LANCZOS)

    def display_profiles(self):
        for widget in self.frame_profile.winfo_children():
            widget.destroy()
        self.profile_buttons_dict.clear()
        self.profile_tooltips_dict.clear()
        self.items = []
        self.layout = []
        self.hover_index = None
        self.photo = None

        # The whole carousel is drawn into ONE image shown on a plain canvas:
        # moving/resizing several CTk widgets per frame is what made it jerky.
        self.scale = tk.ScalingTracker.get_widget_scaling(self.frame_profile)
        cw, ch = int(self.CAROUSEL_W * self.scale), int(self.ICON_AREA_H * self.scale)
        self.canvas = ttk.Canvas(self.frame_profile, width=cw, height=ch, bg="#000001",
                                 highlightthickness=0, bd=0)
        self.canvas.place(x=0, y=0)
        self.canvas_image_id = None
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<Button-3>", self.on_canvas_right_click)
        self.canvas.bind("<Motion>", self.on_canvas_motion)
        self.canvas.bind("<Leave>", lambda e: self._set_hover(None))

        self.name_label = tk.CTkLabel(self.frame_profile, text="", fg_color="#000001",
                                      text_color="#F0E6D2", font=tk.CTkFont(size=15, weight="bold"))
        self.name_label.place(relx=0.5, y=126, anchor="center")
        self.rank_label = tk.CTkLabel(self.frame_profile, text="", fg_color="#000001",
                                      text_color="#C8AA6E", font=tk.CTkFont(size=12))
        self.rank_label.place(relx=0.5, y=148, anchor="center")

        if not self.profiles:
            self.name_label.configure(text="Aucun compte — ajoute-en un avec +")
            self.render()
            return

        default_image = self._prepare_image(PIL.Image.open("assets\\Default.jpg"))

        for profile in self.profiles:
            riot_id = profile["Riot_id"]
            item = {"profile": profile, "base": default_image, "opgg": None}
            self.items.append(item)

            cache_data = self.cache.get(riot_id)
            fresh = (
                cache_data
                and cache_data.get("last_request_time")
                and cache_data["last_request_time"] + (3600 * 3) > time.time()
            )
            icon_path = (
                f"assets\\summoner_icon\\{os.path.basename(cache_data['image_url'])}"
                if cache_data and cache_data.get("image_url") else None
            )
            if fresh and icon_path and os.path.exists(icon_path):
                try:
                    item["base"] = self._prepare_image(PIL.Image.open(icon_path))
                    item["opgg"] = cache_data["opgg_data"]
                    continue
                except Exception as e:
                    print(f"Cache image load error: {e}")
            threading.Thread(target=self.fetch_and_cache, args=(profile, riot_id), daemon=True).start()

        n = len(self.items)
        self.target = int(round(self.target)) % n
        self.pos = float(self.target)
        self.render()
        self.update_labels()

    # ---------- data loading ----------

    def fetch_and_cache(self, profile, riot_id):
        try:
            cache_data = self.data_manager.fetch_data(riot_id)
            if not os.path.exists(f"assets\\summoner_icon\\{os.path.basename(cache_data["image_url"])}"):
                download_image(cache_data["image_url"])
            self.cache_manager.set(riot_id, cache_data)

            filename = f"assets\\summoner_icon\\{os.path.basename(cache_data['image_url'])}"
            pil_image = self._prepare_image(PIL.Image.open(filename))

            self.root.after(0, self.update_button_image, profile, riot_id, pil_image, cache_data["opgg_data"])
        except Exception:
            print(f"Data not found on OPGG for account : {riot_id}")

    def update_button_image(self, profile, riot_id, pil_image, opgg_data=None):
        item = next((it for it in self.items if it["profile"]["Riot_id"] == riot_id), None)
        if item is None:
            return
        item["base"] = pil_image
        if opgg_data is not None:
            item["opgg"] = opgg_data
        self.render()
        self.update_labels()

    @staticmethod
    def _rank_text(opgg):
        if not opgg or not opgg.get("tier"):
            return "Unranked"
        division = f" {opgg['division']}" if opgg.get("division") else ""
        lp = f" · {opgg['lp']} LP" if opgg.get("lp") is not None else ""
        return f"{opgg['tier'].capitalize()}{division}{lp}"

    # ---------- carousel rendering / animation ----------

    def _interp(self, dist):
        pts = self.CAROUSEL_POINTS
        dist = min(dist, pts[-1][0])
        for (d0, s0, x0, b0), (d1, s1, x1, b1) in zip(pts, pts[1:]):
            if dist <= d1:
                t = (dist - d0) / (d1 - d0)
                return s0 + (s1 - s0) * t, x0 + (x1 - x0) * t, b0 + (b1 - b0) * t
        return pts[-1][1], pts[-1][2], pts[-1][3]

    def _wrap(self, d):
        n = len(self.items)
        return ((d + n / 2) % n) - n / 2

    def render(self):
        s = self.scale
        cw, ch = int(self.CAROUSEL_W * s), int(self.ICON_AREA_H * s)
        frame = PIL.Image.new("RGB", (cw, ch), (0, 0, 1))  # #000001 = transparent color key
        draw = ImageDraw.Draw(frame)
        cx = self.CAROUSEL_W / 2

        visible = []
        for i, item in enumerate(self.items):
            offset = self._wrap(i - self.pos)
            dist = abs(offset)
            if dist <= 2.95:
                visible.append((dist, offset, i, item))

        layout = []
        # far items first so the centered one is drawn on top
        for dist, offset, i, item in sorted(visible, key=lambda v: -v[0]):
            size, dx, bright = self._interp(dist)
            if i == self.hover_index and dist > 0.5:
                bright = min(1.0, bright + 0.25)
            px = max(2, int(round(size * s)))
            img = item["base"].resize((px, px), PIL.Image.BILINEAR)
            if bright < 0.99:
                img = ImageEnhance.Brightness(img).enhance(bright)
            x0 = int(round((cx + (dx if offset >= 0 else -dx)) * s - px / 2))
            y0 = int(round(self.ICON_CY * s - px / 2))
            frame.paste(img, (x0, y0))
            if dist < 0.5:
                bw = max(1, int(round(2 * s)))
                draw.rectangle([x0 - bw, y0 - bw, x0 + px + bw - 1, y0 + px + bw - 1],
                               outline=(200, 170, 110), width=bw)
            layout.append((x0, y0, px, i))
        self.layout = layout  # topmost last

        if self.photo is None:
            self.photo = ImageTk.PhotoImage(frame)
            self.canvas_image_id = self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        else:
            self.photo.paste(frame)  # in-place update, no flicker

    def _animate(self):
        t = (time.perf_counter() - self.anim_start) / self.ANIM_DURATION
        if t >= 1:
            self.pos = float(self.target)
            self.render()
            self.animating = False
            return
        eased = 1 - (1 - t) ** 3  # ease-out cubic
        self.pos = self.anim_from + (self.target - self.anim_from) * eased
        self.render()
        self.root.after(8, self._animate)

    def go_to(self, target):
        if not self.items:
            return
        # restart the easing from wherever we currently are -> fast clicks stay smooth
        self.anim_from = self.pos
        self.anim_start = time.perf_counter()
        self.target = target
        self.update_labels()
        if not self.animating:
            self.animating = True
            self._animate()

    def _index_at(self, x, y):
        for x0, y0, px, i in reversed(self.layout):
            if x0 <= x < x0 + px and y0 <= y < y0 + px:
                return i
        return None

    def _set_hover(self, index):
        if index != self.hover_index:
            self.hover_index = index
            self.canvas.configure(cursor="hand2" if index is not None else "")
            if not self.animating:
                self.render()

    def on_canvas_motion(self, event):
        self._set_hover(self._index_at(event.x, event.y))

    def on_canvas_click(self, event):
        index = self._index_at(event.x, event.y)
        if index is not None:
            self.on_item_click(index)

    def on_canvas_right_click(self, event):
        index = self._index_at(event.x, event.y)
        if index is not None:
            self.right_click(self.items[index]["profile"], event)

    def step(self, delta):
        self.go_to(self.target + delta)

    def center_index(self):
        return int(round(self.target)) % len(self.items)

    def update_labels(self):
        if not self.items:
            return
        item = self.items[self.center_index()]
        self.name_label.configure(text=item["profile"]["Riot_id"])
        self.rank_label.configure(text=self._rank_text(item["opgg"]) if item["opgg"] is not None else "…")

    def on_item_click(self, index):
        offset = self._wrap(index - self.target)
        if abs(offset) < 0.5:
            self.launch_center()
        else:
            self.go_to(self.target + int(round(offset)))

    def launch_center(self):
        if not self.items:
            return
        profile = self.items[self.center_index()]["profile"]
        script_launch(profile["Username"], profile["Password"], self.choose_game_button.get())

    def show_previous_profiles(self):
        self.step(-1)

    def show_next_profiles(self):
        self.step(1)

    def add_new_account(self):
        new_window = new_account_window(self.root, self.profile_manager)
        self.root.wait_window(new_window.newpage)
        self.root.deiconify()
        self.reload()

    def modify_account(self, data):
        new_window = new_account_window(
            self.root,
            self.profile_manager,
            data=data,
            modify=True
        )

        self.root.wait_window(new_window.newpage)
        self.root.deiconify()
        self.reload()

    def reload(self):
        self.cache = self.cache_manager.load_cache()
        self.load_all()

    def delete_account(self, profile):
        self.profile_manager.delete(profile["Riot_id"])
        self.reload()

    def right_click(self, profile, event):
        self.menu = ttk.Menu(self.root)
        self.menu.add_command(label='delete', command=lambda: self.delete_account(profile))
        self.menu.add_command(label="Modify", command=lambda: self.modify_account(profile))
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def quit_program(self):
        self.root.destroy()

    def move_app(self,e):
        self.root.geometry(f'+{e.x_root}+{e.y_root}')

class new_account_window:
    def __init__(self, root, profile_manager, data=None, modify=False):
        self.profile_manager = profile_manager
        self.root = root
        self.data = data

        self.newpage = tk.CTkToplevel(self.root)
        self.newpage.config(background='#010A13')
        self.root.withdraw()
        self.newpage.geometry("800x500")

        self.frame_entry = tk.CTkFrame(self.newpage, width=300, height=600, corner_radius=0, fg_color="#010A13")
        self.frame_entry.pack(anchor=tk.CENTER, expand=True)

        
        label_font = tk.CTkFont(size=14, weight="bold")

        tk.CTkLabel(self.frame_entry, text="pseudo#id", font=label_font, anchor="w", width=300).pack(pady=(10, 0))
        self.entry_riotID = tk.CTkEntry(self.frame_entry, width=300, height=50)
        self.entry_riotID.pack(pady=(2, 10))

        tk.CTkLabel(self.frame_entry, text="username", font=label_font, anchor="w", width=300).pack(pady=(10, 0))
        self.entry_username = tk.CTkEntry(self.frame_entry, width=300, height=50)
        self.entry_username.pack(pady=(2, 10))

        tk.CTkLabel(self.frame_entry, text="password", font=label_font, anchor="w", width=300).pack(pady=(10, 0))
        self.entry_password = tk.CTkEntry(self.frame_entry, width=300, height=50, show="•")
        self.entry_password.pack(pady=(2, 10))

        if data is not None:
            self.entry_riotID.insert(0, data["Riot_id"])
            self.entry_username.insert(0, data["Username"])
            self.entry_password.insert(0, data["Password"])
            self.old_riot_id = data["Riot_id"]


        if not modify:
            self.register_button = tk.CTkButton(self.newpage, text="🡢", font=tk.CTkFont(weight="bold", size=35), fg_color="#091428", bg_color="#010A13", hover_color="#0A1428", height=60, width=60, corner_radius=15, command=self.account_register)
            self.register_button.place(x=650, y=400)

        if data is not None:
            self.old_riot_id = data["Riot_id"]
            
        if modify:
            self.register_button = tk.CTkButton(
                self.newpage,
                text="🡢",
                font=tk.CTkFont(weight="bold", size=35),
                fg_color="#091428",
                bg_color="#010A13",
                hover_color="#0A1428",
                height=60,
                width=60,
                corner_radius=15,
                command=self.account_modify
            )
            self.register_button.place(x=650, y=400)


    def account_register(self):
        riot_id = self.entry_riotID.get()
        username = self.entry_username.get()
        password = self.entry_password.get()

        if not riot_id or not username or not password:
            ttk.messagebox.showinfo("ERROR", "All fields must be filled")
            return

        riot_ids = [p["Riot_id"] for p in self.profile_manager.get_all()]
        if riot_id in riot_ids:
            ttk.messagebox.showinfo("ERROR", "Riot ID already registered")
            return

        self.profile_manager.add({
            "Riot_id": riot_id,
            "Username": username,
            "Password": password
        })

        self.newpage.destroy()


    def account_modify(self):
        riot_id = self.entry_riotID.get()
        username = self.entry_username.get()
        password = self.entry_password.get()

        self.profile_manager.update(
            self.old_riot_id,
            {
                "Riot_id": riot_id,
                "Username": username,
                "Password": password
            }
        )

        self.newpage.destroy()

if __name__ == "__main__":
    app = main_window()
    app.root.attributes('-topmost', True)
    app.root.attributes('-topmost', False)
    app.root.mainloop()