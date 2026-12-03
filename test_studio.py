import csv
import tempfile
import unittest
from pathlib import Path
from studio import analyze, process, read_csv, report_html, safe_cell

class StudioTests(unittest.TestCase):
    def test_default_keeps_values(self):
        data = [['001',' x '],['001',' x ']]
        self.assertEqual(analyze(['id','name'],data)['rows'],data)

    def test_trim_then_dedup(self):
        result = analyze(['id','name'],[['001',' x '],['001','x'],['002','']],True,True)
        self.assertEqual(result['rows'],[['001','x'],['002','']])
        self.assertEqual(result['summary']['changed_cells'],1)
        self.assertEqual(result['summary']['blank_cells'],1)
        self.assertEqual(result['duplicates'],[[2,1,'除外']])

    def test_no_guessing(self):
        values = [['001','１２３','2026/13/40','1,000','-100']]
        self.assertEqual(analyze(['id','全角','日付','数値','負数'],values,True,True)['rows'],values)

    def test_html_escape(self):
        report = report_html(analyze(['name'],[['<script>alert(1)</script>']]),'<img src=x>')
        self.assertNotIn('<script>',report)
        self.assertIn('&lt;script&gt;',report)

    def test_excel_formula_guard(self):
        for value in ['=1+1',' +1','-1','@test','\tx']:
            self.assertTrue(safe_cell(value).startswith("'"))
        self.assertEqual(safe_cell('0001'),'0001')

    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'input.csv'; output=Path(folder)/'out'
            with source.open('w',encoding='utf-8-sig',newline='') as stream:
                writer=csv.writer(stream);writer.writerows([['id','text'],['001','a,b\nc'],['002','=1+1']])
            original=source.read_bytes()
            process(source,output)
            self.assertEqual(source.read_bytes(),original)
            self.assertEqual(read_csv(output/'cleaned.csv')[1],[['001','a,b\nc'],['002','=1+1']])
            self.assertEqual(read_csv(output/'cleaned-excel-safe.csv')[1][1][1],"'=1+1")
            with self.assertRaises(FileExistsError): process(source,output)

    def test_bad_columns_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'input.csv'
            for content in ['a,a\n1,2','a,b\n1,2,3',',b\n1,2','']:
                source.write_text(content,encoding='utf-8')
                with self.subTest(content=content),self.assertRaises(ValueError): read_csv(source)

    def test_cp932(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'input.csv';source.write_bytes('名前,番号\n見本,001\n'.encode('cp932'))
            self.assertEqual(read_csv(source,'cp932')[1],[['見本','001']])

if __name__ == '__main__': unittest.main()
