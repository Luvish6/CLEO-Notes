def sample_pdf():
    """Two-page PDF with independent text streams."""
    parts = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for sentence in (b"The opening page describes itinerary planning.", b"Basalt is formed by cooling volcanic lava."):
        stream = b"BT /F1 14 Tf 72 700 Td (" + sentence + b") Tj ET"
        parts.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, part in enumerate(parts, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode() + part + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(parts)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(parts)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(output)
