OPTIONAL - make the app work fully offline (no internet request at all)

The PDF reader library (pdf.js) is normally fetched from a public server the first time you upload a PDF.
Only the library is fetched; the notice is never sent. To avoid even that request, download these two files once
(pdf.js version 3.11.174) and place them in THIS folder:

    pdf.min.js
    pdf.worker.min.js

Source: https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js
        https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js

The app uses the files here if they exist. After that you can disconnect from the internet and it still reads PDFs.
