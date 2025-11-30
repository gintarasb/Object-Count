import tkinter as tk
import ctypes

start_x = start_y = 0
rect = None

# Get actual screen size (multi-monitor safe)
user32 = ctypes.windll.user32
screen_w = user32.GetSystemMetrics(0)
screen_h = user32.GetSystemMetrics(1)

def on_mouse_down(event):
    global start_x, start_y, rect
    start_x = root.winfo_pointerx()
    start_y = root.winfo_pointery()
    rect = canvas.create_rectangle(start_x, start_y, start_x, start_y,
                                   outline="red", width=2)

def on_mouse_move(event):
    if rect:
        cur_x = root.winfo_pointerx()
        cur_y = root.winfo_pointery()
        canvas.coords(rect, start_x, start_y, cur_x, cur_y)

def on_mouse_up(event):
    end_x = root.winfo_pointerx()
    end_y = root.winfo_pointery()

    left   = min(start_x, end_x)
    top    = min(start_y, end_y)
    width  = abs(end_x - start_x)
    height = abs(end_y - start_y)

    print("\n✔ Captured screen area:")
    print(f"top: {top}")
    print(f"left: {left}")
    print(f"width: {width}")
    print(f"height: {height}")

    print("\n👉 Use this in your script:")
    print(f'monitor = {{"top": {top}, "left": {left}, "width": {width}, "height": {height}}}\n')

    root.destroy()

root = tk.Tk()
root.attributes("-fullscreen", True)
root.attributes("-alpha", 0.3)
root.configure(bg="black")

canvas = tk.Canvas(root, bg="gray", highlightthickness=0, cursor="crosshair")
canvas.pack(fill="both", expand=True)

canvas.bind("<ButtonPress-1>", on_mouse_down)
canvas.bind("<B1-Motion>", on_mouse_move)
canvas.bind("<ButtonRelease-1>", on_mouse_up)

print("\n🖱 Drag anywhere on the screen to select the area.")
print("Press ESC to cancel.\n")

root.bind("<Escape>", lambda e: root.destroy())

root.mainloop()
