"""
MCP Server that exposes Computer Use capabilities for Claude Code on Linux.

Provides tools for:
- Taking screenshots of the desktop
- Mouse control (click, drag, move, scroll)
- Keyboard input (type text, press keys)
- Screen region zoom
- Display information

Uses xdotool for input simulation and scrot + ImageMagick for screen capture.
"""

import asyncio
import json
import sys
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    TextContent,
    ImageContent,
    Tool,
)

from .computer import Computer

server = Server("computer-use")
computer = Computer()


def _text(msg: str) -> list[TextContent]:
    return [TextContent(type="text", text=msg)]


def _image(b64: str, text: str = "") -> list[TextContent | ImageContent]:
    result: list[TextContent | ImageContent] = []
    if text:
        result.append(TextContent(type="text", text=text))
    result.append(ImageContent(type="image", data=b64, mimeType="image/png"))
    return result


@server.list_tools()
async def list_tools() -> list[Tool]:
    info = computer.display_info
    coord_desc = (
        f"The display is {info['scaled_width']}x{info['scaled_height']} pixels "
        f"(scaled from {info['screen_width']}x{info['screen_height']}). "
        f"All coordinates are in the scaled coordinate space."
    )

    return [
        Tool(
            name="computer_screenshot",
            description=(
                "Take a screenshot of the current desktop. Returns the screenshot as a PNG image. "
                + coord_desc
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="computer_left_click",
            description=(
                "Click the left mouse button at the given coordinates. "
                "Optionally hold a modifier key (shift, ctrl, alt, super) during the click. "
                + coord_desc
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                    "modifier": {
                        "type": "string",
                        "description": "Optional modifier key to hold during click (shift, ctrl, alt, super)",
                        "enum": ["shift", "ctrl", "alt", "super"],
                    },
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_right_click",
            description="Right-click at the given coordinates. " + coord_desc,
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_double_click",
            description="Double-click at the given coordinates. " + coord_desc,
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_triple_click",
            description="Triple-click at the given coordinates (select a line of text). " + coord_desc,
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_middle_click",
            description="Middle-click at the given coordinates. " + coord_desc,
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_mouse_move",
            description="Move the mouse cursor to the given coordinates without clicking. " + coord_desc,
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        ),
        Tool(
            name="computer_left_click_drag",
            description=(
                "Click and drag from start coordinates to end coordinates. "
                "Useful for drag-and-drop, resizing windows, selecting text regions, etc. "
                + coord_desc
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "start_x": {"type": "integer", "description": "Start X coordinate"},
                    "start_y": {"type": "integer", "description": "Start Y coordinate"},
                    "end_x": {"type": "integer", "description": "End X coordinate"},
                    "end_y": {"type": "integer", "description": "End Y coordinate"},
                },
                "required": ["start_x", "start_y", "end_x", "end_y"],
            },
        ),
        Tool(
            name="computer_type",
            description=(
                "Type a text string at the current cursor position. "
                "The text is typed character by character with a small delay. "
                "Use this for entering text into input fields, editors, etc. "
                "For special keys or shortcuts, use computer_key instead."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The text to type"},
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="computer_key",
            description=(
                "Press a key or key combination. Use xdotool key names: "
                "Return, Tab, Escape, BackSpace, Delete, space, "
                "Up, Down, Left, Right, Home, End, Page_Up, Page_Down, "
                "F1-F12, ctrl+c, ctrl+v, ctrl+z, alt+F4, super, ctrl+shift+t, etc. "
                "Multiple keys can be chained with '+' for combos."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "keys": {
                        "type": "string",
                        "description": "Key or key combination (e.g. 'ctrl+s', 'Return', 'alt+Tab')",
                    },
                },
                "required": ["keys"],
            },
        ),
        Tool(
            name="computer_scroll",
            description=(
                "Scroll at the given coordinates in the specified direction. "
                + coord_desc
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate to scroll at"},
                    "y": {"type": "integer", "description": "Y coordinate to scroll at"},
                    "direction": {
                        "type": "string",
                        "enum": ["up", "down", "left", "right"],
                        "description": "Scroll direction",
                    },
                    "amount": {
                        "type": "integer",
                        "description": "Number of scroll clicks (default 3)",
                        "default": 3,
                    },
                },
                "required": ["x", "y", "direction"],
            },
        ),
        Tool(
            name="computer_hold_key",
            description="Hold down a key for a specified duration in seconds.",
            inputSchema={
                "type": "object",
                "properties": {
                    "keys": {
                        "type": "string",
                        "description": "Key or key combination to hold",
                    },
                    "duration": {
                        "type": "number",
                        "description": "Duration in seconds (max 30)",
                    },
                },
                "required": ["keys", "duration"],
            },
        ),
        Tool(
            name="computer_wait",
            description="Wait/pause for a specified duration in seconds. Useful to let UI settle.",
            inputSchema={
                "type": "object",
                "properties": {
                    "duration": {
                        "type": "number",
                        "description": "Duration in seconds (max 30)",
                    },
                },
                "required": ["duration"],
            },
        ),
        Tool(
            name="computer_cursor_position",
            description="Get the current mouse cursor position in scaled coordinates.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="computer_zoom",
            description=(
                "Capture a specific region of the screen at full (unscaled) resolution. "
                "Useful for reading small text or inspecting UI details. "
                "Provide top-left (x1, y1) and bottom-right (x2, y2) coordinates of the region. "
                + coord_desc
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "x1": {"type": "integer", "description": "Top-left X coordinate"},
                    "y1": {"type": "integer", "description": "Top-left Y coordinate"},
                    "x2": {"type": "integer", "description": "Bottom-right X coordinate"},
                    "y2": {"type": "integer", "description": "Bottom-right Y coordinate"},
                },
                "required": ["x1", "y1", "x2", "y2"],
            },
        ),
        Tool(
            name="computer_display_info",
            description="Get information about the display: resolution, scale factor, and coordinate space.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent | ImageContent]:
    try:
        if name == "computer_screenshot":
            b64 = await computer.screenshot()
            return _image(b64, "Screenshot captured successfully.")

        elif name == "computer_left_click":
            msg = await computer.left_click(
                arguments["x"], arguments["y"],
                arguments.get("modifier"),
            )
            # Return a screenshot after click so the model can see the result
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_right_click":
            msg = await computer.right_click(arguments["x"], arguments["y"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_double_click":
            msg = await computer.double_click(arguments["x"], arguments["y"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_triple_click":
            msg = await computer.triple_click(arguments["x"], arguments["y"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_middle_click":
            msg = await computer.middle_click(arguments["x"], arguments["y"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_mouse_move":
            msg = await computer.mouse_move(arguments["x"], arguments["y"])
            return _text(msg)

        elif name == "computer_left_click_drag":
            msg = await computer.left_click_drag(
                arguments["start_x"], arguments["start_y"],
                arguments["end_x"], arguments["end_y"],
            )
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_type":
            msg = await computer.type_text(arguments["text"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_key":
            msg = await computer.key(arguments["keys"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_scroll":
            msg = await computer.scroll(
                arguments["x"], arguments["y"],
                arguments["direction"],
                arguments.get("amount", 3),
            )
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_hold_key":
            msg = await computer.hold_key(arguments["keys"], arguments["duration"])
            return _text(msg)

        elif name == "computer_wait":
            msg = await computer.wait(arguments["duration"])
            b64 = await computer.screenshot()
            return _image(b64, msg)

        elif name == "computer_cursor_position":
            pos = await computer.cursor_position()
            return _text(json.dumps(pos))

        elif name == "computer_zoom":
            b64 = await computer.zoom(
                arguments["x1"], arguments["y1"],
                arguments["x2"], arguments["y2"],
            )
            return _image(b64, f"Zoomed region ({arguments['x1']},{arguments['y1']}) to ({arguments['x2']},{arguments['y2']})")

        elif name == "computer_display_info":
            return _text(json.dumps(computer.display_info, indent=2))

        else:
            return _text(f"Unknown tool: {name}")

    except (ValueError, RuntimeError, TimeoutError) as e:
        return _text(f"Error: {e}")
    except Exception as e:
        return _text(f"Unexpected error: {type(e).__name__}: {e}")


def main():
    async def run():
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                server.create_initialization_options(),
            )

    asyncio.run(run())


if __name__ == "__main__":
    main()
