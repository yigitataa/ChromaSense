import io
import unittest
import numpy as np
from PIL import Image
from fastapi import HTTPException
from backend.bundle import inference
from backend.main import startup, process, Options, heatmap
from backend.render import luminance, colorize

class V2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = startup()
        cls.rgb = Image.open('frontend/public/examples/alps.jpg').resize((421,301))
        cls.gray = luminance(cls.rgb)

    def test_bundle(self):
        self.assertEqual(self.report['result']['test_n'],4000)
        self.assertEqual(self.report['result']['choice']['winner'],'C')
        self.assertEqual(len(self.report['result']['hints']),15)

    def test_reproduce_export(self):
        for k in 'ABC':
            opts=Options(key=k,hints=[dict(x=.25,y=.5,color='#dd3514')],saturation=1.25)
            render=colorize(self.gray,opts)
            expected=inference.colorize(self.gray,key=k,hints=[(105,150,'#dd3514')],saturation=1.25)
            np.testing.assert_array_equal(np.asarray(render),np.asarray(expected))

    def test_no_color(self):
        result=colorize(self.gray,Options(saturation=0))
        np.testing.assert_array_equal(np.asarray(self.gray.convert("RGB")),np.asarray(result))

    def test_bad_inputs(self):
        for args in [dict(key='F'),dict(hints=[dict(x=1,y=0,color='#333333')]),dict(saturation=2.1),
                     dict(hints=[dict(x=.2,y=.2,color='red')]),dict(hints=[dict(x=.2,y=.2,color='#222222')]*11)]:
            with self.assertRaises(ValueError):
                Options(**args)
        with self.assertRaises(HTTPException):
            process(b'not an image',Options())

    def test_heatmap(self):
        _, score = heatmap(self.rgb,self.rgb)
        self.assertAlmostEqual(score,0,places=5)
        delta, score = heatmap(self.rgb,self.gray.convert("RGB"))
        self.assertEqual(delta.size,self.rgb.size)
        self.assertGreater(score,0.)

    def test_gray_reference(self):
        data=io.BytesIO()
        self.gray.save(data,'PNG')
        with self.assertRaises(HTTPException):
            process(data.getvalue(),Options(mode='error'))

    def test_exif_and_png(self):
        exif=Image.Exif()
        exif[274]=6
        data=io.BytesIO()
        self.rgb.save(data,'JPEG',exif=exif)
        r=process(data.getvalue(),Options(mode='export'))
        with Image.open(io.BytesIO(r.body)) as im:
            self.assertEqual(im.size,(301,421))
            self.assertEqual(im.format,'PNG')
            self.assertFalse(im.getexif())

if __name__=='__main__':
    unittest.main()
