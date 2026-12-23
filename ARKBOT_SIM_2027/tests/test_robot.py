import unittest
import numpy as np
from arkbot.model import Robot, PRESETS, STROKE, LEGS, fk, ik, sense, support, planted, MESH
from arkbot.scene import leg_frames


class Kinematics(unittest.TestCase):
    def test_cad_stand(self):
        for i in range(4):
            angles=PRESETS["Stand"]
            frame=leg_frames(i,angles,0)["pad"]
            xyz=(frame@[-83,-162,14,1])[:3]
            np.testing.assert_allclose(xyz,fk(i,angles),atol=1e-8)
            np.testing.assert_allclose(abs(xyz),[155.08343,189.82302,63.22831],atol=.0001)

    def test_round_trip(self):
        rng=np.random.default_rng(712)
        for i in range(4):
            for a in list(PRESETS.values())+list(rng.uniform([10,0,70],[60,55,140],(100,3))):
                np.testing.assert_allclose(ik(i,fk(i,a)),a,atol=.00001)

    def test_reject_preserves_pose(self):
        b=Robot()
        old=b.angles.copy()
        for bad in ([900,0,0],[72.5,70,0],[0,np.nan,0],fk(0,[85,33,122])):
            with self.assertRaises(ValueError): b.target(0,bad)
            np.testing.assert_array_equal(b.angles,old)

    def test_mesh_contact(self):
        b=Robot()
        for name in PRESETS:
            b.preset(name)
            for i,a in enumerate(b.angles):
                c=b.contacts[i]
                self.assertTrue(c.closed)
                self.assertAlmostEqual(c.travel,.5)
                pad=leg_frames(i,a,c.travel)["pad"]
                points=MESH['pad'].reshape(-1,3)@pad[:3,:3].T+pad[:3,3]
                self.assertAlmostEqual(points[:,2].min()+b.height,0,places=5)

    def test_thresholds(self):
        a=PRESETS['Stand']
        z,axis=support(a)
        closed=False
        for d,state in [(-1,'Open'),(0,'Touch'),(.34,'Touch'),(.35,'Closed'),
                        (.24,'Closed'),(.23,'Touch'),(.7,'Overtravel')]:
            c=sense(a,-z-d*axis,closed,.35)
            self.assertEqual(c.state,state)
            self.assertLessEqual(c.travel,STROKE)
            closed=c.closed

    def test_independent_feet(self):
        b=Robot()
        for i in range(4):
            b.target(i,fk(i,b.angles[i])+[0,0,15])
            self.assertFalse(b.contacts[i].closed)
            self.assertEqual(sum(c.closed for c in b.contacts),3)
            b.angles[i]=planted(i,fk(i,b.angles[i]),b.height)
            b.update()
            self.assertTrue(all(c.closed for c in b.contacts))

    def test_walk(self):
        b=Robot()
        lifted=set()
        for phase in np.linspace(0,1,401):
            b.step(phase)
            self.assertGreaterEqual(sum(c.closed for c in b.contacts),3)
            self.assertTrue(all(c.excess<.001 for c in b.contacts))
            lifted.update(i for i,c in enumerate(b.contacts) if c.gap>18)
        self.assertEqual(lifted,set(range(4)))
        end=b.angles.copy()
        b.step(0)
        np.testing.assert_allclose(b.angles,end)

if __name__ == '__main__':unittest.main()
