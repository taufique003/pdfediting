FROM public.ecr.aws/lambda/python:3.12

# Install LibreOffice + core/metric-compatible fonts + Noto (Arabic & international)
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
    && dnf clean all

# Copy any extra custom fonts you add (optional)
COPY fonts/ /usr/share/fonts/custom/
RUN fc-cache -fv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

# Lambda handler
CMD ["main.handler"]
