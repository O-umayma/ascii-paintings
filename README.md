# ASCII paintings in Python

Short vertical videos where a picture is painted with text characters while the code that draws it is shown underneath.

| The Starry Night | The Kiss | Balloons |
| --- | --- | --- |
| ![The Starry Night](previews/starry_night.png) | ![The Kiss](previews/the_kiss.png) | ![Balloons](previews/balloons.png) |

- `starry_night.py`: after Vincent van Gogh, 1889
- `the_kiss.py`: after Gustav Klimt, 1908
- `balloons.py`: hot air balloons from dawn to night

## Run it

You need Python 3 and [ffmpeg](https://ffmpeg.org).

```
pip install -r requirements.txt
python starry_night.py
```

This writes `starry_night.mp4` (1080 x 1920, 30 fps). Add a time in seconds to save one frame instead:

```
python starry_night.py 27
```

The other two scripts work the same way.

## Change it

Settings such as colours, length and glow are near the top of each file. If the script can't find a font, add the path of a monospace font to `FONTS`.

## How it works

Each frame is a grid of small colour dots made with NumPy. A character is placed on every cell, then Pillow draws the code panel and ffmpeg joins the frames into a video. In The Starry Night, about 30,000 brush strokes follow a map of wind directions, which is what makes the sky swirl.

## Credits

The idea for the painting videos came from a reel by @alpersahintech on Instagram. The code here was written from scratch in Python with the help of Claude.
