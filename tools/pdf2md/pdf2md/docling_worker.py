"""Docling on one page range, in its own process so that memory is returned after each batch.
Usage: python -m pdf2md.docling_worker <pdf> <first> <last> <out.json> <config.json>. No OCR, no picture description."""
import json, sys


def main(src, first, last, out, config_path):
    config = json.load(open(config_path))
    from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import AcceleratorOptions, PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    o = PdfPipelineOptions(do_ocr=False, do_table_structure=True, do_picture_description=False,
                           do_picture_classification=False, generate_picture_images=True,
                           images_scale=config["images_scale"],
                           accelerator_options=AcceleratorOptions(num_threads=config["threads"], device="cpu"),
                           layout_batch_size=2, table_batch_size=2, max_pages_in_flight=2)
    o.table_structure_options.mode = TableFormerMode.ACCURATE if config["table_mode"] == "accurate" else TableFormerMode.FAST
    o.table_structure_options.do_cell_matching = True
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=o, backend=PyPdfiumDocumentBackend)})
    doc = conv.convert(src, page_range=(int(first), int(last))).document
    with open(out, "w") as f:
        json.dump(doc.export_to_dict(), f, ensure_ascii=False, sort_keys=True)


if __name__ == "__main__":
    main(*sys.argv[1:6])
