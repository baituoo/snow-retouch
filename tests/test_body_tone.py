"""Body colour should follow the chosen person, even under a shared preset."""
from types import SimpleNamespace
import unittest

import numpy as np

import complexion
import regions


def pair(other=(210, 174, 125), other_face=(204, 118, 90)):
    rgb = np.zeros((100, 180, 3), np.uint8) + 37
    owner = np.zeros((50, 90), np.int32)
    owner[:, 45:] = 1
    masks = np.zeros((100, 180, len(regions.REGIONS)), np.float32)
    for x, stop, body, face in ((15, 65, (128, 103, 88), (157, 107, 101)),
                                (95, 171, other, other_face)):
        rgb[48:94,x:stop] = body
        masks[48:94,x:stop,regions.REGIONS.index('body')] = 1
        rgb[6:39,x:stop] = face
        masks[6:39,x:stop,regions.REGIONS.index('skin')] = 1
    return SimpleNamespace(image=rgb, person_map=owner, faces=[object(),object()],masks=masks)


def render(doc, p, protect=None):
    out = doc.image.copy()
    regions.scene(out, doc, p, protect)
    return out


class BodyTone(unittest.TestCase):
    def test_other_person_does_not_set_the_colour_reference(self):
        a, b = pair(), pair((63, 76, 70), (144, 195, 169))
        for key in ('bodyMatch', 'bodyEven'):
            for p in ({key:100}, {'faces':{'0':{key:100}}}):
                with self.subTest(key=key, shared=key in p):
                    first, second = render(a,p), render(b,p)
                    self.assertTrue(np.array_equal(first[:,:90],second[:,:90]))
                    self.assertFalse(np.array_equal(first[70,40],a.image[70,40]))
                    self.assertTrue(np.array_equal(first[:40],a.image[:40]))
                    if 'faces' in p:
                        self.assertTrue(np.array_equal(first[:,90:],a.image[:,90:]))

    def test_no_reference_from_another_face_or_protected_skin(self):
        doc = pair()
        protect = np.zeros(doc.image.shape[:2],np.uint8)
        protect[:42,:90] = 255
        protect[70:,90:] = 255
        out = render(doc,{'bodyMatch':100},protect)
        self.assertTrue(np.array_equal(out[:,:90],doc.image[:,:90]))
        self.assertTrue(np.array_equal(out[70:],doc.image[70:]))
        self.assertFalse(np.array_equal(out[56,120],doc.image[56,120]))
        doc.masks[:,:90,regions.REGIONS.index('skin')]=0
        out = render(doc,{'bodyMatch':100})
        self.assertTrue(np.array_equal(out[:,:90],doc.image[:,:90]))

    def test_profile_override_and_no_detected_people(self):
        doc = pair()
        controls = {'bodyEven':80,'faceGroups':{'0':'男','1':'男'},
                    'profiles':{'男':{'bodyEven':0}},'faces':{'1':{'bodyEven':55}}}
        out = render(doc,controls)
        self.assertTrue(np.array_equal(out[:,:90],doc.image[:,:90]))
        self.assertGreater(int(out[65,123,1]),int(doc.image[65,123,1]))
        doc.faces = []
        doc.person_map = None
        out = render(doc,{'bodyEven':80})
        self.assertGreater(int(out[65,123,1]),int(doc.image[65,123,1]))
        self.assertTrue(np.array_equal(out[:40],doc.image[:40]))

    def test_low_light_lift_preserves_warmth_without_tinting_neutrals(self):
        skin = np.full((40,56,3),[93,53,31],np.float32)
        light = np.full(skin.shape[:2], 62., np.float32)
        alpha = np.ones_like(light)
        change = complexion.even_body(skin,light,alpha)[1][18,25]
        self.assertGreater(change[2],0)
        self.assertGreater(change[0],change[1])
        self.assertGreater(change[1],change[2])
        neutral = complexion.even_body(np.full_like(skin,62),light,alpha)[1][18,25]
        self.assertAlmostEqual(float(np.ptp(neutral)),0,places=5)
        bright = complexion.even_body(np.full_like(skin,155),light+93,alpha)[1][18,25]
        self.assertTrue(np.allclose(bright,7.9,atol=1e-4,rtol=0))


if __name__ == '__main__':
    unittest.main()
