"""Optional layout check. Scientific counts are independently checkable with the standard library."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from research.paper.visibility_figure import panels


class InvoiceFigure(TestCase):
    def test_example_matches_observed_and_hypothetical_histograms(self):
        data, fees, (observed, other) = panels()
        self.assertEqual((sum(observed), sum(other)), (18, 18))
        self.assertEqual((observed[-1], other[-1]), (8, 0))
        self.assertEqual(data["totals"], [492, 396])
        for counts in (observed, other):
            self.assertEqual(sum(x*y for x, y in zip(fees, counts, strict=True)), 492)


@skipUnless(all(find_spec(module) for module in ("reportlab", "matplotlib", "PIL", "pypdf")),
            "PDF review dependencies are optional")
class ReadingCopy(TestCase):
    def test_page_anchors_references_and_image_scale(self):
        from pypdf import PdfReader
        from reportlab.platypus import Image
        from research.paper.reading_copy import AREA, bibliography, fonts, layout, produce, sections
        with TemporaryDirectory() as td:
            path = Path(td)/"reading.pdf"
            produce(path)
            with path.open("rb") as fp:
                doc = PdfReader(fp)
                pages = sections()
                self.assertEqual(len(doc.pages), len(pages))
                self.assertEqual(len(doc.outline), len(pages))
                self.assertEqual(doc.metadata.author, "Anonymous")
                links = {str(a.get_object()["/A"]["/URI"]) for p in doc.pages for a in p.annotations or ()}
                self.assertEqual(links, set(bibliography()))
                self.assertIn("References", doc.pages[-1].extract_text())
            with self.assertRaises(FileExistsError):
                produce(path)
        fonts()
        images = []
        for blocks in pages.values():
            for item, _ in layout(blocks, 10)[0]:
                if isinstance(item, Image):
                    images.append(item)
                    self.assertEqual(item.drawWidth, AREA)
                    self.assertAlmostEqual(item.drawHeight/item.drawWidth, item.imageHeight/item.imageWidth)
        self.assertGreaterEqual(len(images), 3)

    def test_unrecognized_equations_cannot_receive_stale_typesetting(self):
        from research.paper.reading_copy import equation
        with self.assertRaises(ValueError):
            equation("$$\ne_g(s,a) = c(s,a) + changed.\n$$", 11)
        with self.assertRaises(ValueError):
            equation("$$\nW(y)-N(x)=wrong acceptance credit and choice contribution\n$$", 11)
