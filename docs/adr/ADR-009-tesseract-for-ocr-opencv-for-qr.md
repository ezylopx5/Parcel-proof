# ADR-009: Tesseract for OCR, OpenCV for QR

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** Rekognition is gone. OpenCV can decode QR codes but cannot read text.
- **Decision:** Tesseract (already installed) through its command line, wrapped in `providers/ocr_tesseract.py`; OpenCV `QRCodeDetector` for the seal.
- **Consequences:** Label text is less accurate than Rekognition. Order IDs are printed large on the mock labels to help.
