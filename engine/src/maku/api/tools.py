"""The tools Maku downloads (downloads.json): how each one is, fetching it, and taking a model
off the PC again. ffmpeg comes on first run; a speech model the first time the owner makes
subtitles at its quality. Settings > AI and tools lists everything Maku uses: those, the model
that comes inside Maku, and what Windows has."""

import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status

from maku.api.common import ApiModel, Database, Toolbox
from maku.speech import MODELS
from maku.tools import (
    SHIPPED,
    Download,
    Progress,
    Shipped,
    State,
    ToolBusyError,
    ToolNeededError,
    manifest,
)

router = APIRouter()


class Tool(ApiModel):
    id: str
    name: str
    version: str
    purpose: str
    licence: str
    size: int
    # Fetched on the setup's Tools step, or the first time the owner asks for what needs it.
    when: Literal["setup", "asked"]
    state: State
    done: int  # bytes downloaded so far
    problem: str | None


def _tool(item: Download, progress: Progress) -> Tool:
    return Tool(
        id=item.id,
        name=item.name,
        version=item.version,
        purpose=item.purpose,
        licence=item.licence,
        size=item.size or 0,
        when=item.when,
        state=progress.state,
        done=progress.done,
        problem=progress.problem,
    )


class UsedTool(ApiModel):
    """Something Maku uses, for Settings > AI and tools: an AI model or a tool, what it's for,
    who makes it, its official page, and how it stands on this PC."""

    id: str
    name: str
    version: str
    purpose: str
    licence: str
    maker: str  # "OpenAI"; "" where Settings doesn't name one
    home: str  # its official page
    kind: Literal["model", "tool"]
    # Maku downloads it; it comes inside Maku; or Windows has it (the installer fetches it if not).
    source: Literal["download", "shipped", "windows"]
    when: Literal["setup", "asked"] | None  # a download's: on first run, or when first needed
    size: int  # in bytes; 0 for Windows' own
    state: State | Literal["shipped", "windows"]
    done: int  # bytes downloaded so far
    problem: str | None
    removable: bool  # a model fetched when asked, on this PC now: it can come off again


@router.get("/tools/all")
def everything(toolbox: Toolbox) -> list[UsedTool]:
    """Everything Maku uses: what it downloads, in the installer's order, then what comes inside
    Maku, then what Windows has."""
    status_of = {item.id: progress for item, progress in toolbox.status()}
    downloads: list[UsedTool] = []
    windows: list[UsedTool] = []
    for item in manifest():
        progress = status_of.get(item.id)
        if progress is None:  # the installer's: Windows' own
            windows.append(_used(item, "windows", "windows"))
        else:
            downloads.append(_used(item, "download", progress.state, progress))
    return downloads + [_shipped(model) for model in SHIPPED] + windows


def _used(
    item: Download,
    source: Literal["download", "windows"],
    state: State | Literal["windows"],
    progress: Progress | None = None,
) -> UsedTool:
    return UsedTool(
        id=item.id,
        name=item.name,
        version=item.version,
        purpose=item.purpose,
        licence=item.licence,
        maker=item.maker,
        home=item.home,
        kind=item.kind,
        source=source,
        when=item.when if source == "download" else None,
        size=item.size or 0,
        state=state,
        done=progress.done if progress else 0,
        problem=progress.problem if progress else None,
        removable=source == "download" and item.when == "asked" and state == "ready",
    )


def _shipped(model: Shipped) -> UsedTool:
    return UsedTool(
        id=model.id,
        name=model.name,
        version=model.version,
        purpose=model.purpose,
        licence=model.licence,
        maker=model.maker,
        home=model.home,
        kind="model",
        source="shipped",
        when=None,
        size=model.size(),
        state="shipped",
        done=0,
        problem=None,
        removable=False,
    )


@router.delete("/tools/{tool_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(tool_id: str, toolbox: Toolbox, conn: Database) -> Response:
    """Takes a model fetched when asked off this PC, to free its room: it comes down again the
    next time it's needed. Not while subtitles that need it wait in the queue."""
    item = next((each for each in manifest() if each.id == tool_id and each.by == "maku"), None)
    if item is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Maku doesn't download anything called {tool_id}."
        )
    quality = next((name for name, model in MODELS.items() if model == tool_id), None)
    if quality is not None and _waited_for(conn, quality):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Subtitles at {quality.title()} are in the queue. "
            f"Remove {item.name} once they're made.",
        )
    try:
        toolbox.remove(tool_id)
    except KeyError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Maku doesn't download anything called {tool_id}."
        ) from None
    except (ToolNeededError, ToolBusyError) as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _waited_for(conn: sqlite3.Connection, quality: str) -> bool:
    """Subtitles at this quality are queued or being made."""
    found = conn.execute(
        """SELECT 1 FROM jobs WHERE kind = 'subtitles' AND method = ?
             AND state IN ('queued', 'running') LIMIT 1""",
        (quality,),
    ).fetchone()
    return found is not None


@router.get("/tools")
def tools(toolbox: Toolbox) -> list[Tool]:
    """What Maku downloads to work with, and whether each is ready."""
    return [_tool(item, progress) for item, progress in toolbox.status()]


@router.post("/tools/{tool_id}/download", status_code=status.HTTP_202_ACCEPTED)
def download(tool_id: str, toolbox: Toolbox) -> Tool:
    """Starts downloading a tool, unless it's ready or already on its way."""
    try:
        toolbox.start(tool_id)
    except KeyError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Maku doesn't download anything called {tool_id}."
        ) from None
    return next(_tool(item, progress) for item, progress in toolbox.status() if item.id == tool_id)
