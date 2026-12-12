"""pdf2md: derived Markdown copy of a PDF source, every block with its PDF page, and the check of the copy against the PDF."""
VERSION = "0.2.0"

DEFAULT_CONFIG = {
    "batch_pages": 20,          # Docling converts this many pages per process (memory bound of the machine)
    "threads": 2,
    "images_scale": 2.0,        # figure images at 144 dpi
    "table_mode": "accurate",
    "untagged_tables": "opendataloader",  # tables of an untagged PDF taken from OpenDataLoader (decision D10)
    "table_match_iou": 0.3,
    "empty_cell_limit": 0.5,    # PDS.R17
    "coverage_threshold": 0.98,  # PDS.R13
    "table_word_limit": 0.02,   # PDS.R15
    "row_agreement_limit": 0.9,  # PDS.R16
    "rules": [],                # PDS.R18 domain rule sets: "register", "electrical"
}
