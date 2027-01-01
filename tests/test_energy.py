import unittest
from wattwatch.energy import Reading, Integrator, Model, Interval, counter_delta, DailyPlan


def gauge(t,w,key="g",group="GPU",source="fixture"):
    return Reading(key,key,group,source,t,w)


def counter(t,j,span=100000):
    return Reading("c","CPU","CPU","counter",t,None,counter_j=j,counter_range_j=span)


class EnergyTests(unittest.TestCase):
    def test_exact_trapezoid_and_gaps(self):
        e=Integrator()
        self.assertFalse(e.update([gauge(0,50)])[1])
        _, result=e.update([gauge(2,150)])
        self.assertEqual(result[0].joules,200)
        self.assertFalse(e.update([gauge(40,200)])[1])
        self.assertFalse(e.update([gauge(42,None)])[1])
        self.assertFalse(e.update([gauge(44,100)])[1])
        self.assertFalse(e.update([gauge(46,100,source="changed")])[1])
        self.assertFalse(e.update([])[1])
        self.assertFalse(e.update([gauge(48,100)])[1])

    def test_wrap_reset_and_plausibility(self):
        self.assertEqual(counter_delta(99950,50,100000,2),100)
        self.assertIsNone(counter_delta(50000,50,100000,2))
        self.assertIsNone(counter_delta(100,20000,100000,2))
        self.assertIsNone(counter_delta(100,200,1000,2))
        self.assertIsNone(counter_delta(100,None,100000,2))
        e=Integrator()
        self.assertIsNone(e.update([counter(0,1000)])[0][0].watts)
        shown, intervals=e.update([counter(2,1200)])
        self.assertEqual(shown[0].watts,100)
        self.assertEqual(intervals[0].joules,200)

    def test_model_missing_and_wall(self):
        readings=[gauge(0,60,key="cpu",group="CPU"),gauge(0,100)]
        self.assertIsNone(Model().power(readings))
        self.assertIsNone(Model(ram=10,drives=5,other=5,efficiency=90).power(readings))
        m=Model(ram=10,drives=5,other=5,efficiency=90,sensor_gpu=True)
        self.assertAlmostEqual(m.power(readings),200)
        i=[Interval("cpu","CPU","sensor",2,120), Interval("g","GPU","sensor",2,200)]
        self.assertAlmostEqual(m.energy(i,readings,2),400)
        self.assertIsNone(m.energy(i[:1],readings,2))
        self.assertIsNone(m.energy(i,readings,20))
        self.assertEqual(Model(wall=123).energy([],[],2),246)
        self.assertEqual(Model(cpu=0,gpu=0,ram=0,drives=0,other=0,efficiency=80).power([]),0)
        self.assertIsNone(Model(cpu=float("nan"),gpu=0,ram=0,drives=0,other=0,efficiency=80).power([]))

    def test_reset_does_not_bridge(self):
        e=Integrator();e.update([gauge(0,100)]);e.reset()
        self.assertFalse(e.update([gauge(2,100)])[1])


class BudgetTests(unittest.TestCase):
    def test_schedule_and_cost(self):
        plan = DailyPlan(200, 8, 40, 2, 0, 30)
        self.assertEqual(plan.off_hours, 14)
        out = plan.project(7.25)
        self.assertAlmostEqual(out["daily_kwh"], 1.68)
        self.assertAlmostEqual(out["period_kwh"], 50.4)
        self.assertAlmostEqual(out["period_rub"], 365.4)
        self.assertIsNone(plan.project()["period_rub"])

    def test_invalid_schedules(self):
        for args in ((200, 21, 40, 4), (float("nan"), 1, 1, 1),
                     (100, -1, 50, 2), (100, 1, 50, 1, 0, 0),
                     (100, 1, 50, 1, 0, 2.5), (100, 1, 50, 1, -1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                DailyPlan(*args)
        with self.assertRaises(ValueError):
            DailyPlan(100, 1, 50, 1).project(-1)
