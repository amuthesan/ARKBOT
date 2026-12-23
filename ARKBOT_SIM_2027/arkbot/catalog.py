"""The numbered movement syllabus. Durations are simulation seconds."""
from dataclasses import dataclass

# Keep the original numbers so existing notes and saved references remain valid.
DISABLED = {
    39: 'Begging forced the body upright without checking whether the rear legs could hold it.',
    46: 'The roll was imposed directly. No ground forces or servo torque drove the recovery.',
    47: 'The robot balanced on two feet by script. The model lacks mass distribution and feedback control.',
}

GROUPS = ('Walking','Body','Terrain','Gestures','Dynamics')
@dataclass(frozen=True)
class Motion:
    number: int
    name: str
    duration: float
    lesson: str

    @property
    def group(self):
        return GROUPS[min(4,(self.number-1)//10)]

    @property
    def camera(self):
        if self.number in (5,6,7,8,14,15,16,28,30,35): return 'Top'
        if self.number in (3,4,12,17,19,20,23,24,26,33,39,41,42,43,44,47,48): return 'Profile'
        if self.number in (13,25,38,46): return 'Front'
        return 'Orbit'


MOVES=[Motion(i,*row) for i,row in enumerate([
 ('Crawl gait',2.72,'Watch one foot clear the floor while the other three stay planted.'),
 ('Trot gait',1.40,'Front left and rear right move together. The opposite diagonal takes the next step.'),
 ('Pace gait',1.65,'Both left feet lift together, then both right feet. Compare the contact rows with the trot.'),
 ('Bounding gait',1.15,'The front pair and rear pair alternate as the chassis pitches.'),
 ('Crab walk',2.8,'Follow the sideways travel across the grid while the nose stays forward.'),
 ('Diagonal walk',2.72,'The body travels forward and left without changing heading.'),
 ('Pivot turn',3.2,'Each landing rotates the stance around the chassis centre.'),
 ('Curved walking',3.6,'The outer feet cover a longer arc than the inner feet.'),
 ('Stealth walk',4.2,'A low chassis and shallow, overlapping support phases keep the motion compact.'),
 ('High-step walk',3.6,'Each swing rises well above the floor before the foot moves forward.'),
 ('Body height adjustment',4.,'The knees open and close while all four foot targets remain fixed.'),
 ('Pitch',4.,'Front and rear leg lengths change in opposite directions to tip the nose.'),
 ('Roll',4.,'The left and right sides trade height without moving the feet.'),
 ('Yaw',4.,'The body turns between four fixed feet. Compare this with the pivot turn.'),
 ('Body translation',5.,'The chassis slides forward and sideways within a stationary stance.'),
 ('Body circle',4.5,'The chassis centre traces an ellipse while the four contacts stay closed.'),
 ('Sit',4.5,'The rear drops first while the front pair supports the raised nose.'),
 ('Lie down',5.,'The legs fold into a low resting pose, pause, then extend together.'),
 ('Stretch',5.,'The front pair reaches forward as the rear rises.'),
 ('Push-ups',4.,'Count two dips and watch all four knees bend together.'),
 ('Adaptive ground detection',5.,'The front feet probe two different heights. Each descent ends at its own surface.'),
 ('Uneven terrain walking',6.,'The feet step between pads of different heights while the body stays level.'),
 ('Stair climbing',8.,'The front pair steps up one at a time. The rear pair follows on the lower treads.'),
 ('Stair descending',8.,'The front feet reach down to the next tread before the rear feet follow.'),
 ('Slope compensation',5.,'A lateral slope rises under the robot. The uphill legs shorten to keep the chassis level.'),
 ('Obstacle crossing',11.,'Watch the front feet clear the rail, then the rear feet as the body moves past it.'),
 ('Missing ground detection',5.,'The front left foot searches over a gap. With no contact, it withdraws to the last foothold.'),
 ('Slip recovery',4.,'The front right foot slides out. The chassis shifts away before the foot lifts and replants.'),
 ('Three-legged walking',4.,'Front left stays tucked. Watch the two-contact intervals during each remaining swing.'),
 ('Automatic balancing',5.,'The chassis shifts toward the supporting feet before a diagonal corner lifts.'),
 ('Paw shake',4.,'The front left paw reaches forward and moves vertically twice.'),
 ('Wave hello',4.2,'The raised front right paw sweeps from side to side.'),
 ('Play bow',4.,'The nose dips while the rear rises and the front feet reach forward.'),
 ('Happy dance',4.,'Alternating front taps accompany a side-to-side body bounce.'),
 ('Moonwalk',4.,'One diagonal glides along the floor as the other lifts and sweeps back. The sliding is intentional.'),
 ('Body ripple',4.,'A travelling wave shifts height and tilt from front to rear.'),
 ('Curious body tilt',4.5,'A small yaw leads into a held side tilt, then the robot looks the other way.'),
 ('Stretch after waking',6.,'The robot rises from rest, stretches one side and then the other.'),
 ('Begging pose',4.,'Rear-leg support has not been established.'),
 ('Sleep and wake',7.,'The robot settles low, breathes gently and stands in two stages.'),
 ('Running trot',.84,'Diagonal pairs alternate with brief airborne intervals. Slow playback reveals the flight phase.'),
 ('Galloping',.96,'The paws land in a staggered sequence with a short aerial phase.'),
 ('Vertical jump',1.8,'A crouch precedes takeoff, a ballistic flight and a cushioned landing.'),
 ('Forward jump',1.9,'Horizontal travel during flight carries all four feet to a new landing position.'),
 ('Emergency recovery stance',3.,'A sudden tilt triggers two diagonal steps into a wider, lower stance.'),
 ('Self-righting after falling',5.,'Roll dynamics must be solved before this motion can be simulated.'),
 ('Two-legged balancing',4.8,'A balance controller and a mass model are required.'),
 ('Controlled landing',1.9,'The front pair touches first. The knees flex to absorb the drop before standing.'),
],1)]
