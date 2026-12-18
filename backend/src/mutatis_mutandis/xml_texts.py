
"""Routes for serving source XML and its HTML presentation."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from lxml import etree

from mutatis_mutandis.lib.corpus_config import CORPUS_INPUT_DIRS


router = APIRouter(tags=["texts"])


# Keep the stylesheets alongside this module's package.
STYLESHEET_DIR = Path(__file__).resolve().parent / "stylesheets"

CME_STYLESHEET_PATH = STYLESHEET_DIR / "cme_dark.xsl"
TEI_STYLESHEET_PATH = STYLESHEET_DIR / "eebo_tei_p5_dark.xsl"

TEI_NAMESPACE = "http://www.tei-c.org/ns/1.0"


def resolve_corpus_file(corpus: str, filepath: str) -> Path:
    configured_root = CORPUS_INPUT_DIRS.get(corpus)
    if configured_root is None:
        raise HTTPException(status_code=404, detail="Unknown corpus")

    if (
        not filepath
        or "\\" in filepath
        or any(part in ("", ".", "..") for part in filepath.split("/"))
    ):
        raise HTTPException(status_code=400, detail="Invalid filepath")

    root = Path(configured_root).resolve()

    # Accept paths stored relative to CORPUS_ROOT_DIR as well as
    # paths already relative to CORPUS_INPUT_DIRS[corpus].
    parts = filepath.split("/")
    if parts[0] == root.name:
        parts = parts[1:]

    try:
        path = root.joinpath(*parts).resolve(strict=True)
        path.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid filepath")
    except (FileNotFoundError, OSError):
        raise HTTPException(status_code=404, detail="File not found")

    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return path


def select_stylesheet(xml_doc: etree._ElementTree) -> Path:
    """Select the stylesheet appropriate to the XML document format."""

    root = xml_doc.getroot()
    qname = etree.QName(root)

    if qname.localname == "ETS" and qname.namespace is None:
        return CME_STYLESHEET_PATH

    if qname.localname == "TEI" and qname.namespace == TEI_NAMESPACE:
        return TEI_STYLESHEET_PATH

    raise HTTPException(
        status_code=422,
        detail=(
            "Unsupported XML document format. "
            f"Root element: {root.tag!r}"
        ),
    )


@lru_cache(maxsize=2)
def get_xslt(stylesheet_path: Path) -> etree.XSLT:
    """Load and compile a stylesheet once per application process."""

    if not stylesheet_path.is_file():
        raise RuntimeError(
            f"HTML transformation stylesheet not found: {stylesheet_path}"
        )

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
    )

    stylesheet_doc = etree.parse(
        str(stylesheet_path),
        parser,
    )

    return etree.XSLT(
        stylesheet_doc,
        access_control=etree.XSLTAccessControl.DENY_ALL,
    )


def transform_xml_to_html(xml_path: Path) -> str:
    """Transform a source XML document into HTML."""

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        remove_comments=False,
    )

    try:
        xml_doc = etree.parse(str(xml_path), parser)
    except etree.XMLSyntaxError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid XML document: {exc}",
        ) from exc

    # Select the stylesheet from the document's root element
    # and namespace.
    stylesheet_path = select_stylesheet(xml_doc)

    try:
        result = get_xslt(stylesheet_path)(xml_doc)
    except (etree.XSLTApplyError, RuntimeError) as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not transform XML document",
        ) from exc

    return str(result)


@router.get(
    "/xml/{corpus}/{filepath:path}",
    response_class=FileResponse,
)
def get_source_xml(corpus: str, filepath: str) -> FileResponse:
    """Return the original XML file."""

    path = resolve_corpus_file(corpus, filepath)

    if path.suffix.lower() not in {".xml", ".sgml", ".sgm"}:
        raise HTTPException(
            status_code=400,
            detail="This endpoint only serves XML/SGML files",
        )

    return FileResponse(
        path,
        media_type="application/xml",
    )


@router.get(
    "/texts/{corpus}/{filepath:path}",
    response_class=HTMLResponse,
)
def get_html_text(corpus: str, filepath: str) -> HTMLResponse:
    """Return the HTML presentation of a source XML document."""

    path = resolve_corpus_file(corpus, filepath)

    if path.suffix.lower() not in {".xml", ".sgml", ".sgm"}:
        raise HTTPException(
            status_code=400,
            detail="This endpoint only transforms XML/SGML files",
        )

    html = transform_xml_to_html(path)

    return HTMLResponse(
        content=html,
        media_type="text/html",
    )
