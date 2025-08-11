import tkinter as tk

def move_pointer(event):
    # Move the red circle to current mouse position
    canvas.coords(pointer, event.x - 10, event.y - 10, event.x + 10, event.y + 10)

root = tk.Tk()
root.attributes('-topmost', True)       # Always on top
root.attributes('-transparentcolor', 'white')  # Make white color transparent
root.overrideredirect(True)              # Remove window border/title
root.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")  # Fullscreen

canvas = tk.Canvas(root, bg='white', highlightthickness=0)
canvas.pack(fill='both', expand=True)

# Draw a red circle
pointer = canvas.create_oval(0, 0, 20, 20, fill='red', outline='')

# Bind mouse motion to move pointer circle
root.bind('<Motion>', move_pointer)

root.mainloop()
