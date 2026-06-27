"""Generate the synthetic eval book `the_veltrine_handbook.docx`.

The book is ENTIRELY invented (a fictional mariner's guild manual) so that the
only way to answer the eval questions correctly is to retrieve from the text —
the LLM cannot fall back on world knowledge. Headings are real Word styles so
both the legacy python-docx parser and Docling pick up chapter structure.

Regenerate with:  python build_book.py
(requires python-docx, already a project dependency)
"""

from pathlib import Path

from docx import Document

OUT = Path(__file__).with_name("the_veltrine_handbook.docx")

# (heading, [paragraphs]) — chapters are Heading 1, subsections Heading 2.
CHAPTERS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Chapter 1: The Veltrine Sea",
        [
            ("body",
             "The Veltrine Sea is an inland body of brackish water enclosed by the "
             "Karn Highlands to the north and the Saltreach Flats to the south. "
             "At its centre the water reaches a recorded depth of 412 fathoms, the "
             "deepest point known to the Guild and named the Hollow of Sef."),
            ("Heading 2", "The Amber Current"),
            ("body",
             "A warm flow called the Amber Current circles the sea in a clockwise "
             "ring. The Amber Current moves at roughly three knots in summer and "
             "carries drifting beds of goldweed that mariners use to judge their "
             "position when the sky is overcast."),
        ],
    ),
    (
        "Chapter 2: Vessels of the Guild",
        [
            ("body",
             "The standard working vessel of the Guild is the Halcyon-class skiff, "
             "a shallow-draught boat built for the sea's sudden squalls. Each "
             "Halcyon skiff is twenty-six spans long and crewed by four mariners."),
            ("Heading 2", "Hull Construction"),
            ("body",
             "Hulls are laid from silverpine, a pale timber prized because it does "
             "not rot in brackish water. Silverpine is sealed with a varnish of "
             "rendered amberwax, which must be reapplied every forty days at sea."),
        ],
    ),
    (
        "Chapter 3: Navigation by the Three Moons",
        [
            ("body",
             "Veltrine mariners navigate by three moons named Oss, Pell, and Veil. "
             "Oss is the largest and rises first each night, while Veil is the "
             "faintest and is visible only in the dry season."),
            ("Heading 2", "The Pell Cycle"),
            ("body",
             "The moon Pell completes a full cycle every nineteen nights. Guild "
             "navigators time long crossings to the Pell cycle because the tides "
             "run highest on the third night after Pell turns full."),
        ],
    ),
    (
        "Chapter 4: Trade Goods and Cargo",
        [
            ("body",
             "The most valuable cargo carried across the Veltrine is saltglass, a "
             "translucent mineral harvested from the Saltreach Flats. A single "
             "crate of saltglass weighs eleven stone and is sealed with a blue "
             "Guild wax to prove it has been weighed honestly."),
            ("Heading 2", "Weighing and Tariffs"),
            ("body",
             "Every cargo is weighed at the Tollhouse of Marn before departure. The "
             "Guild tariff is one part in twelve of the assessed value, paid in "
             "stamped copper rounds called marks."),
        ],
    ),
    (
        "Chapter 5: Guild Ranks and Duties",
        [
            ("body",
             "The Guild recognises four ranks: deckhand, mariner, pilot, and "
             "Tidewarden. The Tidewarden is the highest rank and is the only "
             "officer permitted to open the sealed charts of the Hollow of Sef."),
            ("Heading 2", "The Tidewarden's Oath"),
            ("body",
             "Each Tidewarden swears the Oath of Still Water, promising never to "
             "abandon a foundering vessel within sight. Breaking the oath is "
             "punished by permanent removal from the Guild rolls."),
        ],
    ),
    (
        "Chapter 6: Storms and Safety",
        [
            ("body",
             "The most dangerous weather on the Veltrine is the Greywall, a wall of "
             "fast grey cloud that advances from the west. When a Greywall is "
             "sighted, mariners have on average twenty minutes before it strikes."),
            ("Heading 2", "Squall Protocol"),
            ("body",
             "Squall protocol requires the crew to reef the mainsail, drop the "
             "stone anchor known as the holdfast, and lash themselves to the "
             "centre rail. The holdfast anchor weighs ninety pounds and is kept at "
             "the stern of every Halcyon skiff."),
        ],
    ),
]


def build() -> Path:
    doc = Document()
    doc.add_heading("The Veltrine Mariner's Handbook", level=0)
    doc.add_paragraph(
        "A field manual of the Veltrine Mariners' Guild. This work is fictional "
        "and was written to test retrieval-grounded question answering."
    )
    for heading, paras in CHAPTERS:
        doc.add_heading(heading, level=1)
        for style, text in paras:
            if style == "Heading 2":
                doc.add_heading(text, level=2)
            else:
                doc.add_paragraph(text)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print(f"wrote {path} ({path.stat().st_size} bytes)")
