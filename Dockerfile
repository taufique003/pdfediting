FROM public.ecr.aws/lambda/python:3.12

# Install LibreOffice + metric-compatible & international/Arabic fonts + Tesseract OCR (eng + ara)
RUN dnf install -y \
    libreoffice \
    libreoffice-writer \
    libreoffice-calc \
    fontconfig \
    liberation-fonts \
    google-crosextra-carlito-fonts \
    google-crosextra-caladea-fonts \
    google-noto-sans-fonts \
    google-noto-sans-arabic-fonts \
    ghostscript \
    qpdf \
    tesseract \
    tesseract-langpack-eng \
    tesseract-langpack-ara \
    && dnf clean all

# Refresh font cache (if you later add a fonts/ folder to GitHub, uncomment the line below)
# COPY fonts/ /usr/share/fonts/custom/
RUN fc-cache -fv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

# Lambda handler
CMD ["main.handler"]
