import unittest

from power_monitor.tariff import Slab, Tariff


def make_tariff():
    return Tariff(
        slabs=[
            Slab(up_to_kwh=100, rate_per_kwh=3.0),
            Slab(up_to_kwh=200, rate_per_kwh=4.5),
            Slab(up_to_kwh=None, rate_per_kwh=8.0),
        ],
        fixed_charge=50.0,
        tax_percent=5.0,
    )


class TestTariff(unittest.TestCase):
    def test_within_first_slab(self):
        cost = make_tariff().cost(50, include_fixed=False)
        self.assertAlmostEqual(cost.energy_charge, 150.0)
        self.assertEqual(len(cost.slab_lines), 1)

    def test_crossing_slabs(self):
        # 100*3 + 100*4.5 + 50*8 = 300 + 450 + 400 = 1150
        cost = make_tariff().cost(250, include_fixed=False)
        self.assertAlmostEqual(cost.energy_charge, 1150.0)
        self.assertEqual([line["units_kwh"] for line in cost.slab_lines],
                         [100, 100, 50])

    def test_exactly_on_slab_boundary(self):
        cost = make_tariff().cost(100, include_fixed=False)
        self.assertAlmostEqual(cost.energy_charge, 300.0)
        self.assertEqual(len(cost.slab_lines), 1)

    def test_fixed_charge_and_tax(self):
        # (150 + 50) * 1.05 = 210
        cost = make_tariff().cost(50)
        self.assertAlmostEqual(cost.total, 210.0)
        self.assertAlmostEqual(cost.tax_amount, 10.0)

    def test_zero_energy(self):
        cost = make_tariff().cost(0)
        self.assertAlmostEqual(cost.energy_charge, 0.0)
        self.assertAlmostEqual(cost.total, 52.5)  # fixed charge + tax

    def test_monthly_projection(self):
        # 10 kWh in 1 day -> 300 kWh/month.
        cost = make_tariff().projected_monthly_cost(10, observed_days=1)
        self.assertAlmostEqual(cost.energy_kwh, 300.0)

    def test_invalid_inputs(self):
        tariff = make_tariff()
        with self.assertRaises(ValueError):
            tariff.cost(-1)
        with self.assertRaises(ValueError):
            tariff.projected_monthly_cost(10, observed_days=0)
        with self.assertRaises(ValueError):
            Tariff(slabs=[])
        with self.assertRaises(ValueError):  # limits not increasing
            Tariff(slabs=[Slab(200, 3.0), Slab(100, 4.0)])
        with self.assertRaises(ValueError):  # open slab not last
            Tariff(slabs=[Slab(None, 3.0), Slab(100, 4.0)])

    def test_energy_beyond_closed_slabs_rejected(self):
        tariff = Tariff(slabs=[Slab(100, 3.0)])
        with self.assertRaises(ValueError):
            tariff.cost(150)


if __name__ == "__main__":
    unittest.main()
