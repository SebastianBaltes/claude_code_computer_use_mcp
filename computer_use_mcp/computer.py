"""
Computer Use implementation for Linux using xdotool and scrot.
Handles screenshots, mouse control, keyboard input, scrolling, and coordinate scaling.
"""

import asyncio
import base64
import math
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

OUTPUT_DIR = "/tmp/computer-use-mcp-outputs"

TYPING_DELAY_MS = 12
TYPING_GROUP_SIZE = 50

# API image constraints
MAX_LONG_EDGE = 1568
MAX_TOTAL_PIXELS = 1_150_000

# xdotool click button mappings
CLICK_BUTTONS = {
    "left_click": "1",
    "right_click": "3",
    "middle_click": "2",
    "double_click": "--repeat 2 --delay 50 1",
    "triple_click": "--repeat 3 --delay 50 1",
}

SCROLL_BUTTONS = {
    "up": "4",
    "down": "5",
    "left": "6",
    "right": "7",
}


def _get_display_prefix() -> str:
    display = os.environ.get("DISPLAY", ":1")
    return f"DISPLAY={display} "


def _get_screen_size() -> tuple[int, int]:
    """Get the current screen resolution via xdpyinfo."""
    display_prefix = _get_display_prefix()
    try:
        result = subprocess.run(
            f"{display_prefix}xdpyinfo | grep dimensions",
            shell=True, capture_output=True, text=True, timeout=5,
        )
        # Output like: "  dimensions:    1920x1080 pixels (508x285 millimeters)"
        line = result.stdout.strip()
        dims = line.split()[1]  # "1920x1080"
        w, h = dims.split("x")
        return int(w), int(h)
    except Exception:
        return 1920, 1080  # fallback


def get_scale_factor(width: int, height: int) -> float:
    """Calculate the scale factor to meet API image constraints."""
    long_edge = max(width, height)
    total_pixels = width * height

    long_edge_scale = MAX_LONG_EDGE / long_edge
    total_pixels_scale = math.sqrt(MAX_TOTAL_PIXELS / total_pixels)

    return min(1.0, long_edge_scale, total_pixels_scale)


class Computer:
    """Handles all computer interactions: screenshots, mouse, keyboard."""

    def __init__(self):
        self.screen_width, self.screen_height = _get_screen_size()
        self.scale = get_scale_factor(self.screen_width, self.screen_height)
        self.scaled_width = int(self.screen_width * self.scale)
        self.scaled_height = int(self.screen_height * self.scale)
        self._display_prefix = _get_display_prefix()
        self._xdotool = f"{self._display_prefix}xdotool"
        Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

    def _to_screen_coords(self, x: int, y: int) -> tuple[int, int]:
        """Scale API coordinates back to actual screen coordinates."""
        if self.scale >= 1.0:
            return x, y
        return round(x / self.scale), round(y / self.scale)

    def _validate_coords(self, x: int, y: int) -> tuple[int, int]:
        """Validate and convert API-space coordinates to screen-space."""
        if x < 0 or y < 0:
            raise ValueError(f"Coordinates ({x}, {y}) must be non-negative")
        if x > self.scaled_width or y > self.scaled_height:
            raise ValueError(
                f"Coordinates ({x}, {y}) are outside display bounds "
                f"({self.scaled_width}x{self.scaled_height})"
            )
        return self._to_screen_coords(x, y)

    async def _run(self, cmd: str, timeout: float = 15.0) -> tuple[str, str]:
        """Run a shell command asynchronously."""
        proc = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise TimeoutError(f"Command timed out: {cmd}")
        return stdout.decode().strip(), stderr.decode().strip()

    async def screenshot(self) -> str:
        """Take a screenshot and return it as a base64-encoded PNG string, scaled down for the API."""
        path = Path(OUTPUT_DIR) / f"screenshot_{uuid4().hex}.png"
        scaled_path = Path(OUTPUT_DIR) / f"scaled_{uuid4().hex}.png"

        try:
            # Take screenshot with scrot
            cmd = f"{self._display_prefix}scrot -o {path}"
            await self._run(cmd)

            if not path.exists():
                raise RuntimeError("scrot did not produce output file")

            # Scale down for API if needed
            if self.scale < 1.0:
                resize_cmd = (
                    f"convert {path} -resize {self.scaled_width}x{self.scaled_height}! "
                    f"{scaled_path}"
                )
                await self._run(resize_cmd)
                result_path = scaled_path if scaled_path.exists() else path
            else:
                result_path = path

            data = base64.b64encode(result_path.read_bytes()).decode()
            return data
        finally:
            path.unlink(missing_ok=True)
            scaled_path.unlink(missing_ok=True)

    async def left_click(self, x: int, y: int, modifier: str | None = None) -> str:
        sx, sy = self._validate_coords(x, y)
        parts = [self._xdotool, f"mousemove --sync {sx} {sy}"]
        if modifier:
            parts.append(f"keydown {modifier}")
        parts.append(f"click {CLICK_BUTTONS['left_click']}")
        if modifier:
            parts.append(f"keyup {modifier}")
        await self._run(" ".join(parts))
        return f"Left clicked at ({x}, {y})"

    async def right_click(self, x: int, y: int) -> str:
        sx, sy = self._validate_coords(x, y)
        await self._run(f"{self._xdotool} mousemove --sync {sx} {sy} click {CLICK_BUTTONS['right_click']}")
        return f"Right clicked at ({x}, {y})"

    async def middle_click(self, x: int, y: int) -> str:
        sx, sy = self._validate_coords(x, y)
        await self._run(f"{self._xdotool} mousemove --sync {sx} {sy} click {CLICK_BUTTONS['middle_click']}")
        return f"Middle clicked at ({x}, {y})"

    async def double_click(self, x: int, y: int) -> str:
        sx, sy = self._validate_coords(x, y)
        await self._run(f"{self._xdotool} mousemove --sync {sx} {sy} click {CLICK_BUTTONS['double_click']}")
        return f"Double clicked at ({x}, {y})"

    async def triple_click(self, x: int, y: int) -> str:
        sx, sy = self._validate_coords(x, y)
        await self._run(f"{self._xdotool} mousemove --sync {sx} {sy} click {CLICK_BUTTONS['triple_click']}")
        return f"Triple clicked at ({x}, {y})"

    async def mouse_move(self, x: int, y: int) -> str:
        sx, sy = self._validate_coords(x, y)
        await self._run(f"{self._xdotool} mousemove --sync {sx} {sy}")
        return f"Mouse moved to ({x}, {y})"

    async def left_click_drag(self, start_x: int, start_y: int, end_x: int, end_y: int) -> str:
        ssx, ssy = self._validate_coords(start_x, start_y)
        sex, sey = self._validate_coords(end_x, end_y)
        cmd = (
            f"{self._xdotool} mousemove --sync {ssx} {ssy} "
            f"mousedown 1 mousemove --sync {sex} {sey} mouseup 1"
        )
        await self._run(cmd)
        return f"Dragged from ({start_x}, {start_y}) to ({end_x}, {end_y})"

    async def type_text(self, text: str) -> str:
        """Type text string using xdotool, in chunks to avoid issues."""
        for i in range(0, len(text), TYPING_GROUP_SIZE):
            chunk = text[i:i + TYPING_GROUP_SIZE]
            cmd = f"{self._xdotool} type --delay {TYPING_DELAY_MS} -- {shlex.quote(chunk)}"
            await self._run(cmd, timeout=30.0)
        return f"Typed {len(text)} characters"

    async def key(self, keys: str) -> str:
        """Press key or key combination (e.g., 'ctrl+s', 'Return', 'alt+F4')."""
        cmd = f"{self._xdotool} key -- {shlex.quote(keys)}"
        await self._run(cmd)
        return f"Pressed key: {keys}"

    async def scroll(
        self, x: int, y: int, direction: str, amount: int = 3
    ) -> str:
        if direction not in SCROLL_BUTTONS:
            raise ValueError(f"Invalid scroll direction: {direction}. Use: up, down, left, right")
        if amount < 1:
            raise ValueError("scroll_amount must be >= 1")
        sx, sy = self._validate_coords(x, y)
        button = SCROLL_BUTTONS[direction]
        cmd = f"{self._xdotool} mousemove --sync {sx} {sy} click --repeat {amount} {button}"
        await self._run(cmd)
        return f"Scrolled {direction} by {amount} at ({x}, {y})"

    async def hold_key(self, keys: str, duration: float) -> str:
        if duration < 0 or duration > 30:
            raise ValueError("Duration must be between 0 and 30 seconds")
        escaped = shlex.quote(keys)
        await self._run(
            f"{self._xdotool} keydown {escaped} && sleep {duration} && "
            f"{self._xdotool} keyup {escaped}",
            timeout=duration + 10,
        )
        return f"Held key {keys} for {duration}s"

    async def wait(self, duration: float) -> str:
        if duration < 0 or duration > 30:
            raise ValueError("Duration must be between 0 and 30 seconds")
        await asyncio.sleep(duration)
        return f"Waited {duration} seconds"

    async def cursor_position(self) -> dict:
        """Get current cursor position in API-scaled coordinates."""
        stdout, _ = await self._run(f"{self._xdotool} getmouselocation --shell")
        # Parse "X=123\nY=456\n..."
        parts = {}
        for line in stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                parts[k] = int(v)
        raw_x = parts.get("X", 0)
        raw_y = parts.get("Y", 0)
        # Scale to API space
        api_x = round(raw_x * self.scale)
        api_y = round(raw_y * self.scale)
        return {"x": api_x, "y": api_y}

    async def zoom(self, x1: int, y1: int, x2: int, y2: int) -> str:
        """Capture a zoomed-in region of the screen at full resolution. Returns base64 PNG."""
        # Convert API coords to screen coords
        sx1, sy1 = self._to_screen_coords(x1, y1)
        sx2, sy2 = self._to_screen_coords(x2, y2)

        if sx1 >= sx2 or sy1 >= sy2:
            raise ValueError("Invalid zoom region: top-left must be before bottom-right")

        full_path = Path(OUTPUT_DIR) / f"full_{uuid4().hex}.png"
        crop_path = Path(OUTPUT_DIR) / f"zoom_{uuid4().hex}.png"

        try:
            # Take full screenshot
            await self._run(f"{self._display_prefix}scrot -o {full_path}")

            if not full_path.exists():
                raise RuntimeError("Failed to capture screenshot for zoom")

            # Crop to region
            w = sx2 - sx1
            h = sy2 - sy1
            crop_cmd = f"convert {full_path} -crop {w}x{h}+{sx1}+{sy1} +repage {crop_path}"
            await self._run(crop_cmd)

            if not crop_path.exists():
                raise RuntimeError("Failed to crop screenshot for zoom")

            data = base64.b64encode(crop_path.read_bytes()).decode()
            return data
        finally:
            full_path.unlink(missing_ok=True)
            crop_path.unlink(missing_ok=True)

    @property
    def display_info(self) -> dict:
        return {
            "screen_width": self.screen_width,
            "screen_height": self.screen_height,
            "scaled_width": self.scaled_width,
            "scaled_height": self.scaled_height,
            "scale_factor": round(self.scale, 4),
        }
