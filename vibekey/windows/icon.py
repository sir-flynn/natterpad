"""Draws the app's icon: a microphone on a coloured tile."""
from PIL import Image, ImageDraw

_SIZE = 256


def draw_icon(colour: str) -> Image.Image:
    image = Image.new("RGBA", (_SIZE, _SIZE))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 248, 248), radius=56, fill=colour)
    draw.rounded_rectangle((98, 44, 158, 150), radius=30, fill="white")
    draw.arc((72, 84, 184, 182), start=0, end=180, fill="white", width=16)
    draw.line((128, 180, 128, 212), fill="white", width=16)
    draw.line((92, 212, 164, 212), fill="white", width=16)
    return image
