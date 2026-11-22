"""Export the research article with Word for layout verification."""

from pathlib import Path
import pythoncom
import win32com.client

root = Path(__file__).resolve().parent.parent
source = root / "Bai_bao_khoa_hoc_HM_Spark_ALS_A5.docx"
target = root / ".hm_article_qa.pdf"

pythoncom.CoInitialize()
word = win32com.client.DispatchEx("Word.Application")
word.Visible = False
word.DisplayAlerts = 0
try:
    doc = word.Documents.Open(str(source), ReadOnly=True, AddToRecentFiles=False)
    try:
        doc.Repaginate()
        doc.ExportAsFixedFormat(str(target), 17)
    finally:
        doc.Close(False)
finally:
    word.Quit()
    pythoncom.CoUninitialize()

print(target)
