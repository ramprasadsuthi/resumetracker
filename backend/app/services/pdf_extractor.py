import io

class ResumePDFError(ValueError):
    pass

def extract_pdf(data: bytes) -> tuple[str, bool]:
    try:
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.is_encrypted:
            raise ResumePDFError("This PDF is password protected.")
        text = "\n".join(page.get_text("text") for page in doc).strip()
        if len(text) < 30:
            try:
                import pytesseract
                from PIL import Image
                pages = []
                for page in doc:
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    pages.append(pytesseract.image_to_string(image))
                text = "\n".join(pages).strip()
            except Exception:
                return text, True
        if not text:
            raise ResumePDFError("No readable text found. This may be a scanned PDF; OCR is unavailable or did not detect text.")
        return text, False
    except ResumePDFError:
        raise
    except Exception as exc:
        raise ResumePDFError("Could not read this PDF. Please check that it is a valid, unencrypted PDF.") from exc
