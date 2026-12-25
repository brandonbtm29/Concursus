"""Material property library.

Solids are nominal room-temperature handbook values and vary with grade; check them against
your own data before trusting an absolute number. Water and air carry temperature-dependent
correlations that use the solved temperature ``T`` when heat transfer is in the model and the
model's reference temperature otherwise.

Keys: k W/(m K), rho kg/m3, cp J/(kg K), mu Pa s, sigma S/m, eps_r -, eps_loss - (loss factor), mu_r -, E Pa, nu -,
alpha 1/K (linear expansion), beta 1/K (volumetric expansion of a fluid), mu_a 1/m (absorption of
light, base e), mu_s 1/m (reduced scattering of light). No library material carries mu_a or mu_s:
they depend on wavelength and grade, so give your own.
"""
from .expr import ExprError

SOURCES = {
    "water": "rho: Kell (1975) fit, 0-100 C; mu: Vogel form 2.414e-5*10^(247.8/(T-140)), about 2.5 %; "
             "k: quadratic fit to the IAPWS reference table, 0-100 C; cp constant (within 1 %, 0-100 C)",
    "air": "ideal gas at 1 atm; Sutherland viscosity and conductivity; valid about 200-600 K",
    "other": "nominal room-temperature handbook values",
}

_TC = "(T-273.15)"
LIBRARY: dict[str, dict] = {
    "water": {
        "rho": f"(999.83952+16.945176*{_TC}-7.9870401e-3*{_TC}^2-46.170461e-6*{_TC}^3"
               f"+105.56302e-9*{_TC}^4-280.54253e-12*{_TC}^4*{_TC})/(1+16.87985e-3*{_TC})",
        "mu": "2.414e-5*exp(2.302585093*247.8/(T-140))",
        "k": "-0.5752+6.397e-3*T-8.151e-6*T^2",
        "cp": 4182.0, "sigma": 5.5e-6, "eps_r": 78.4, "mu_r": 1.0, "beta": 2.07e-4,
    },
    "air": {
        "rho": "101325*0.0289647/(R_gas*T)",
        "mu": "1.716e-5*(T/273.15)^1.5*(273.15+110.4)/(T+110.4)",
        "k": "0.0241*(T/273.15)^1.5*(273.15+194)/(T+194)",
        "cp": 1006.0, "sigma": 0.0, "eps_r": 1.0006, "mu_r": 1.0, "beta": "1/T",
    },
    "copper": dict(k=400.0, rho=8960.0, cp=385.0, sigma=5.96e7, eps_r=1.0, mu_r=1.0, E=117e9, nu=0.34, alpha=16.5e-6),
    "aluminum": dict(k=237.0, rho=2700.0, cp=897.0, sigma=3.77e7, eps_r=1.0, mu_r=1.0, E=69e9, nu=0.33, alpha=23.1e-6),
    "steel": dict(k=45.0, rho=7850.0, cp=475.0, sigma=4.0e6, eps_r=1.0, mu_r=100.0, E=200e9, nu=0.29, alpha=12e-6),
    "stainless 316": dict(k=14.0, rho=8000.0, cp=500.0, sigma=1.35e6, eps_r=1.0, mu_r=1.0, E=193e9, nu=0.27, alpha=16e-6),
    "titanium": dict(k=21.9, rho=4506.0, cp=523.0, sigma=2.4e6, eps_r=1.0, mu_r=1.0, E=116e9, nu=0.32, alpha=8.6e-6),
    "silicon": dict(k=148.0, rho=2329.0, cp=700.0, sigma=1e-3, eps_r=11.7, mu_r=1.0, E=160e9, nu=0.22, alpha=2.6e-6),
    "glass (borosilicate)": dict(k=1.14, rho=2230.0, cp=830.0, sigma=1e-12, eps_r=4.6, mu_r=1.0, E=63e9, nu=0.20, alpha=3.3e-6),
    "PDMS": dict(k=0.16, rho=970.0, cp=1460.0, sigma=1e-13, eps_r=2.75, mu_r=1.0, E=1.5e6, nu=0.49, alpha=3.0e-4),
    "PTFE": dict(k=0.25, rho=2200.0, cp=1000.0, sigma=1e-16, eps_r=2.1, mu_r=1.0, E=0.5e9, nu=0.46, alpha=1.2e-4),
    "HDPE": dict(k=0.46, rho=950.0, cp=1900.0, sigma=1e-15, eps_r=2.3, mu_r=1.0, E=1.0e9, nu=0.42, alpha=1.5e-4),
    "polypropylene": dict(k=0.2, rho=905.0, cp=1920.0, sigma=1e-14, eps_r=2.2, mu_r=1.0, E=1.5e9, nu=0.42, alpha=1.0e-4),
    "PMMA": dict(k=0.19, rho=1180.0, cp=1470.0, sigma=1e-14, eps_r=3.0, mu_r=1.0, E=3.0e9, nu=0.37, alpha=7.0e-5),
    "epoxy (FR4)": dict(k=0.3, rho=1900.0, cp=1100.0, sigma=1e-13, eps_r=4.5, mu_r=1.0, E=22e9, nu=0.15, alpha=1.8e-5),
}


def lookup(spec) -> dict:
    """A material given as a library name, a dict of properties, or a dict with ``base``."""
    if spec is None:
        return {}
    if isinstance(spec, str):
        if spec not in LIBRARY:
            from difflib import get_close_matches
            near = get_close_matches(spec, LIBRARY, 1, 0.6)
            some = ", ".join(list(LIBRARY)[:5])
            raise ExprError(f"there is no material '{spec}' in the library. "
                            + (f"Did you mean {near[0]}? " if near else "")
                            + f"Known names include {some}. Run 'concursus list materials' for all of them.")
        return dict(LIBRARY[spec])
    if not isinstance(spec, dict):
        raise ExprError(f"a material is a library name such as copper, or its properties such as {{k: 0.6}}, not '{spec}'")
    out = lookup(spec["base"]) if spec.get("base") else {}
    out.update({k: v for k, v in spec.items() if k != "base"})
    return out
