"""Where the answers of the verification suite come from.

``SOURCES`` lists every work once, with a DOI, an ISBN or an address. ``ABOUT`` says for each case what kind
of answer it is compared with and which works to look in. The records of the works were checked against
Crossref or a library catalogue in December 2026. That shows that a work exists and is cited correctly. The
formulas themselves were derived or checked by numbers for this project, and not every book was opened.

A case without a line here fails ``tests/test_verification_sources.py``, and so does a work no case uses.
"""
from __future__ import annotations

KINDS = {
    "exact": "a formula or series that solves the same equations",
    "benchmark": "numbers published for a test problem",
    "program": "another program, or the same equations solved in a separate way",
}

SOURCES = {
    # books
    "bird": "R. B. Bird, W. E. Stewart and E. N. Lightfoot, Transport Phenomena, revised 2nd ed., Wiley, 2007. ISBN 978-0-470-11539-8",
    "bird_polymer": "R. B. Bird, R. C. Armstrong and O. Hassager, Dynamics of Polymeric Liquids, vol. 1, Fluid Mechanics, "
                    "2nd ed., Wiley, 1987. ISBN 978-0-471-80245-7",
    "batchelor": "G. K. Batchelor, An Introduction to Fluid Dynamics, Cambridge University Press, 2000. doi:10.1017/CBO9780511800955",
    "bates_watts": "D. M. Bates and D. G. Watts, Nonlinear Regression Analysis and Its Applications, Wiley, 1988. doi:10.1002/9780470316757",
    "bear": "J. Bear, Dynamics of Fluids in Porous Media, 1972, reprinted by Dover. ISBN 978-0-486-65675-5",
    "blevins": "R. D. Blevins, Formulas for Natural Frequency and Mode Shape, Van Nostrand Reinhold, 1979",
    "boley": "B. A. Boley and J. H. Weiner, Theory of Thermal Stresses, Wiley, 1960, reprinted by Dover. ISBN 978-0-486-69579-2",
    "bonet": "J. Bonet and R. D. Wood, Nonlinear Continuum Mechanics for Finite Element Analysis, 2nd ed., Cambridge University "
             "Press, 2008. doi:10.1017/CBO9780511755446",
    "born_wolf": "M. Born and E. Wolf, Principles of Optics, 7th ed., Cambridge University Press, 1999. doi:10.1017/CBO9781139644181",
    "carslaw": "H. S. Carslaw and J. C. Jaeger, Conduction of Heat in Solids, 2nd ed., Clarendon Press, Oxford, 1959",
    "crank": "J. Crank, The Mathematics of Diffusion, 2nd ed., Clarendon Press, Oxford, 1975. ISBN 978-0-19-853411-2",
    "ferry": "J. D. Ferry, Viscoelastic Properties of Polymers, 3rd ed., Wiley, 1980. ISBN 978-0-471-04894-7",
    "frank_kamenetskii": "D. A. Frank-Kamenetskii, Diffusion and Heat Exchange in Chemical Kinetics, Princeton University Press, "
                         "1955. doi:10.1515/9781400877195",
    "helfferich": "F. Helfferich and G. Klein, Multicomponent Chromatography: Theory of Interference, Marcel Dekker, 1970. "
                  "https://openlibrary.org/works/OL2913371W",
    "incropera": "F. P. Incropera, D. P. DeWitt, T. L. Bergman and A. S. Lavine, Fundamentals of Heat and Mass Transfer, 6th ed., "
                 "Wiley, 2007. ISBN 978-0-471-45728-2",
    "jackson": "J. D. Jackson, Classical Electrodynamics, 3rd ed., Wiley, 1998. ISBN 978-0-471-30932-1",
    "knoepfel": "H. E. Knoepfel, Magnetic Fields, Wiley, 2000. doi:10.1002/9783527617418",
    "metaxas": "A. C. Metaxas and R. J. Meredith, Industrial Microwave Heating, 1983, reprinted 1988. doi:10.1049/PBPO004E",
    "modest": "M. F. Modest, Radiative Heat Transfer, 3rd ed., Academic Press, 2013. doi:10.1016/C2010-0-65874-3",
    "newman": "J. Newman and K. E. Thomas-Alyea, Electrochemical Systems, 3rd ed., Wiley, 2004. ISBN 978-0-471-47756-3",
    "ruthven": "D. M. Ruthven, Principles of Adsorption and Adsorption Processes, Wiley, 1984. ISBN 978-0-471-86606-0",
    "shah_circular": "R. K. Shah and A. L. London, Laminar Flow Forced Convection in Ducts, Academic Press, 1978, pp. 78-152, "
                     "Circular Duct. doi:10.1016/B978-0-12-020051-1.50010-3",
    "shah_rectangular": "R. K. Shah and A. L. London, Laminar Flow Forced Convection in Ducts, Academic Press, 1978, pp. 196-222, "
                        "Rectangular Ducts. doi:10.1016/B978-0-12-020051-1.50012-7",
    "siegman": "A. E. Siegman, Lasers, University Science Books, 1986",
    "timoshenko": "S. P. Timoshenko and J. N. Goodier, Theory of Elasticity, 3rd ed., McGraw-Hill, 1970",
    # papers
    "ablowitz": "M. J. Ablowitz and A. Zeppetella, Bull. Math. Biol. 41, 835-840 (1979). doi:10.1007/BF02462380",
    "anzelius": "A. Anzelius, Z. Angew. Math. Mech. 6, 291-294 (1926). doi:10.1002/zamm.19260060404",
    "aris": "R. Aris, Proc. R. Soc. Lond. A 235, 67-77 (1956). doi:10.1098/rspa.1956.0065",
    "botella": "O. Botella and R. Peyret, Comput. Fluids 27, 421-433 (1998). doi:10.1016/S0045-7930(98)00002-4",
    "brinkman": "H. C. Brinkman, Appl. Sci. Res. A 1, 27-34 (1949). doi:10.1007/BF02120313",
    "burkhardt": "J. B. Burkhardt et al., J. Environ. Eng. 148, 04021086 (2022), the paper on the EPA's column model. "
                 "doi:10.1061/(ASCE)EE.1943-7870.0001964",
    "cadet": "S. Leweke and E. von Lieres, Comput. Chem. Eng. 113, 274-294 (2018). doi:10.1016/j.compchemeng.2018.02.025",
    "chapman": "D. L. Chapman, Philos. Mag. 25, 475-481 (1913). doi:10.1080/14786440408634187",
    "codata": "P. J. Mohr et al., CODATA recommended values: 2022, Rev. Mod. Phys. 97, 025002 (2025). "
              "doi:10.1103/RevModPhys.97.025002",
    "cowper": "G. R. Cowper, J. Appl. Mech. 33, 335-340 (1966). doi:10.1115/1.3625046",
    "danckwerts": "P. V. Danckwerts, Chem. Eng. Sci. 2, 1-13 (1953). doi:10.1016/0009-2509(53)80001-1",
    "davis": "G. de Vahl Davis, Int. J. Numer. Methods Fluids 3, 249-264 (1983). doi:10.1002/fld.1650030305",
    "farrell": "T. J. Farrell and M. S. Patterson, J. Biomed. Opt. 6, 468-473 (2001). doi:10.1117/1.1412222",
    "glasser": "L. Glasser, A non-linear equation from photopolymerization kinetics, arXiv:physics/0611296 (2006)",
    "glueckauf": "E. Glueckauf and J. I. Coates, J. Chem. Soc., 1315-1321 (1947). doi:10.1039/JR9470001315",
    "gouy": "G. Gouy, J. Phys. Theor. Appl. 9, 457-468 (1910). doi:10.1051/jphystap:019100090045700",
    "greenwood": "J. A. Greenwood and J. B. P. Williamson, Proc. R. Soc. Lond. A 246, 13-31 (1958). doi:10.1098/rspa.1958.0103",
    "hakula": "H. Hakula, A. Rasila and M. Vuorinen, SIAM J. Sci. Comput. 33, 279-302 (2011), table 3 of arXiv:0906.1261. "
              "doi:10.1137/090763603",
    "hall": "K. R. Hall, L. C. Eagleton, A. Acrivos and T. Vermeulen, Ind. Eng. Chem. Fundam. 5, 212-223 (1966). "
            "doi:10.1021/i160018a011",
    "haskell": "R. C. Haskell et al., J. Opt. Soc. Am. A 11, 2727-2741 (1994). doi:10.1364/JOSAA.11.002727",
    "hortmann": "M. Hortmann, M. Peric and G. Scheuerer, Int. J. Numer. Methods Fluids 11, 189-207 (1990). "
                "doi:10.1002/fld.1650110206",
    "jacobs": "P. F. Jacobs, Fundamentals of Stereolithography, Proc. Solid Freeform Fabrication Symp., 196-211 (1992). "
              "https://repositories.lib.utexas.edu/handle/2152/64400",
    "jaime": "U. Jaime-Yepez and H. Wang, arXiv:2610.27274 (2026)",
    "jakubiak": "J. Jakubiak and J. F. Rabek, Polimery 45, 659-663 (2000). doi:10.14314/polimery.2000.659",
    "kamal": "M. R. Kamal and S. Sourour, Polym. Eng. Sci. 13, 59-64 (1973). doi:10.1002/pen.760130110",
    "kohlrausch": "F. Kohlrausch, Ann. Phys. 306, 132-158 (1900). doi:10.1002/andp.19003060107",
    "kolibaba": "T. J. Kolibaba et al., Addit. Manuf. 84, 104082 (2024). doi:10.1016/j.addma.2024.104082",
    "lax": "M. Lax, J. Appl. Phys. 48, 3919-3924 (1977). doi:10.1063/1.324265",
    "lee": "J. H. Lee, R. K. Prud'homme and I. A. Aksay, J. Mater. Res. 16, 3536-3544 (2001). doi:10.1557/jmr.2001.0485",
    "lee_radok": "E. H. Lee, J. R. M. Radok and W. B. Woodward, Trans. Soc. Rheol. 3, 41-59 (1959). doi:10.1122/1.548842",
    "marchi": "C. H. Marchi, R. Suero and L. K. Araki, J. Braz. Soc. Mech. Sci. Eng. 31 (3) (2009). "
              "doi:10.1590/S1678-58782009000300004",
    "mattiasson": "K. Mattiasson, Int. J. Numer. Methods Eng. 17, 145-153 (1981). doi:10.1002/nme.1620170113",
    "morland": "L. W. Morland and E. H. Lee, Trans. Soc. Rheol. 4, 233-263 (1960). doi:10.1122/1.548856",
    "myers": "A. L. Myers and J. M. Prausnitz, AIChE J. 11, 121-127 (1965). doi:10.1002/aic.690110125",
    "ogata": "A. Ogata and R. B. Banks, U.S. Geological Survey Professional Paper 411-A (1961). doi:10.3133/pp411A",
    "park_schapery": "S. W. Park and R. A. Schapery, Int. J. Solids Struct. 36, 1653-1675 (1999). doi:10.1016/S0020-7683(98)00055-9",
    "prater": "C. D. Prater, Chem. Eng. Sci. 8, 284-286 (1958). doi:10.1016/0009-2509(58)85035-6",
    "roache": "P. J. Roache, J. Fluids Eng. 124, 4-10 (2002). doi:10.1115/1.1436090",
    "rosen": "J. B. Rosen, J. Chem. Phys. 20, 387-394 (1952). doi:10.1063/1.1700431",
    "schaefer": "M. Schaefer and S. Turek, Benchmark computations of laminar flow around a cylinder, Notes Numer. Fluid Mech. "
                "52, 547-566 (1996). doi:10.1007/978-3-322-89849-4_39",
    "scipy": "P. Virtanen et al., SciPy 1.0, Nat. Methods 17, 261-272 (2020). doi:10.1038/s41592-019-0686-2",
    "swinehart": "D. F. Swinehart, The Beer-Lambert law, J. Chem. Educ. 39, 333 (1962). doi:10.1021/ed039p333",
    "taylor": "G. I. Taylor, Proc. R. Soc. Lond. A 219, 186-203 (1953). doi:10.1098/rspa.1953.0139",
    "sparrow_1962": "E. M. Sparrow and S. H. Lin, Int. J. Heat Mass Transfer 5, 1111-1115 (1962). doi:10.1016/0017-9310(62)90064-9",
    "sparrow_1965": "E. M. Sparrow and S. H. Lin, Int. J. Heat Mass Transfer 8, 769-779 (1965). doi:10.1016/0017-9310(65)90023-2",
    "terrones": "G. Terrones and A. J. Pearlstein, Macromolecules 34, 3195-3204 (2001). doi:10.1021/ma001235y",
    "thiele": "E. W. Thiele, Ind. Eng. Chem. 31, 916-920 (1939). doi:10.1021/ie50355a027",
    "timoshenko_bimetal": "S. Timoshenko, J. Opt. Soc. Am. 11, 233-255 (1925). doi:10.1364/JOSA.11.000233",
    "turek_hron": "S. Turek and J. Hron, Lect. Notes Comput. Sci. Eng. 53, 371-385 (2006). doi:10.1007/3-540-34596-5_15",
    "warren": "J. A. Warren, J. T. Cabral and J. F. Douglas, Phys. Rev. E 72, 021801 (2005). doi:10.1103/PhysRevE.72.021801",
    "wegscheider": "R. Wegscheider, Z. Phys. Chem. 103, 273-306 (1922; often cited as 1923). doi:10.1515/zpch-1922-10318",
    "wehner": "J. F. Wehner and R. H. Wilhelm, Chem. Eng. Sci. 6, 89-93 (1956). doi:10.1016/0009-2509(56)80014-6",
    "wlf": "M. L. Williams, R. F. Landel and J. D. Ferry, J. Am. Chem. Soc. 77, 3701-3707 (1955). doi:10.1021/ja01619a008",
    # reports and pages
    "abaqus": "Abaqus 2016 Benchmarks Guide, the chapter on NAFEMS benchmarks, where the target values were read. "
              "https://ceae-server.colorado.edu/v2016/books/bmk/",
    "featflow_cylinder": "FeatFlow, Benchmark computations of laminar flow around a cylinder, TU Dortmund. "
                         "https://wwwold.mathematik.tu-dortmund.de/~featflow/en/benchmarks/cfdbenchmarking/flow/dfg_benchmark1_re20.html",
    "featflow_fsi": "FeatFlow, Fluid-structure benchmark, tests CFD and CSM, TU Dortmund, where the values were read. "
                    "https://wwwold.mathematik.tu-dortmund.de/~featflow/en/benchmarks/cfdbenchmarking/fsi_benchmark.html",
    "fluent": "Ansys Fluent Theory Guide, section on the P-1 radiation model",
    "howell_siegel": "J. R. Howell and R. Siegel, Thermal Radiation Heat Transfer, volume 2, NASA SP-164 (1969). "
                     "https://ntrs.nasa.gov/citations/19690020939",
    "nabh": "G. Nabh, On High Order Methods for the Stationary Incompressible Navier-Stokes Equations, University of Heidelberg, "
            "Preprint 42/98 (1998)",
    "nafems": "NAFEMS, The Standard NAFEMS Benchmarks, TNSB Rev. 3 (1990)",
    "nist": "NIST Statistical Reference Datasets, Misra1d. https://www.itl.nist.gov/div898/strd/nls/data/misra1d.shtml",
    "vangenuchten": "M. T. van Genuchten and W. J. Alves, USDA Technical Bulletin 1661 (1982). "
                    "https://ageconsearch.umn.edu/record/157268",
}

# case: (kind, works)
ABOUT = {
    # electric and magnetic
    "kohlrausch": ("exact", "kohlrausch greenwood"),
    "coax_capacitance": ("exact", "jackson"),
    "wire_field": ("exact", "jackson"),
    "solenoid_field": ("exact", "knoepfel"),
    "rf_heating": ("exact", "metaxas"),
    "currents_bc_and_2d": ("exact", "greenwood incropera"),
    "es_layers_and_charge": ("exact", "jackson"),
    "magnetic_material_and_eddy": ("exact", "jackson knoepfel"),
    "square_coax": ("benchmark", "hakula"),
    "saturating_wire": ("exact", "jackson"),
    # flow
    "poiseuille_plane": ("exact", "bird batchelor"),
    "poiseuille_pipe": ("exact", "bird batchelor"),
    "cylinder_benchmark": ("benchmark", "schaefer nabh featflow_cylinder"),
    "brinkman_channel": ("exact", "brinkman"),
    "power_law_pipe": ("exact", "bird_polymer"),
    "power_law_couette": ("exact", "bird_polymer"),
    "cavity": ("benchmark", "hortmann davis"),
    "cavity_strong": ("benchmark", "hortmann"),
    "lid_cavity": ("benchmark", "botella marchi"),
    "flag_drag": ("benchmark", "turek_hron featflow_fsi"),
    "duct_3d": ("exact", "shah_rectangular"),
    "darcy_radial": ("exact", "bear"),
    "darcy_drives_species": ("exact", "danckwerts wehner"),
    "darcy_gravity_and_sources": ("exact", "bear"),
    "flow_hydrostatic": ("exact", "batchelor"),
    "flow_inlet_axi_and_3d": ("exact", "bird batchelor"),
    "flow_radial_source": ("exact", "batchelor"),
    "flow_startup": ("exact", "batchelor"),
    "flow_taylor_couette": ("exact", "bird batchelor"),
    # heat
    "wall_composite": ("exact", "incropera"),
    "cylinder_conduction": ("exact", "carslaw incropera"),
    "erfc_heating": ("exact", "carslaw"),
    "graetz_isothermal": ("exact", "shah_circular"),
    "graetz_flux": ("exact", "shah_circular"),
    "slab_radiation": ("exact", "incropera"),
    "mms_heat": ("exact", "roache"),
    "sphere_generation_3d": ("exact", "carslaw incropera"),
    "nafems_heat": ("benchmark", "nafems abaqus"),
    "heat_anisotropic": ("exact", "carslaw"),
    "heat_coated_sphere": ("exact", "carslaw incropera"),
    "heat_convection_2d_axi": ("exact", "incropera"),
    "heat_thickness_area": ("exact", "incropera"),
    "heat_transient_convection": ("exact", "carslaw incropera"),
    "heat_viscous_couette": ("exact", "bird"),
    "conjugate_pipe": ("exact", "shah_circular incropera"),
    "time_dependent_bc_and_piecewise": ("exact", "carslaw"),
    # solids
    "lame_cylinder": ("exact", "timoshenko"),
    "kirsch": ("exact", "timoshenko"),
    "cantilever": ("exact", "timoshenko cowper"),
    "bimetal": ("exact", "timoshenko_bimetal"),
    "thermal_cylinder": ("exact", "timoshenko"),
    "large_cantilever": ("benchmark", "mattiasson"),
    "cantilever_modes": ("exact", "blevins"),
    "bar_3d": ("exact", "timoshenko"),
    "flag_bending": ("benchmark", "turek_hron featflow_fsi"),
    "nafems_solids": ("benchmark", "nafems abaqus"),
    "solid_3d_bending": ("exact", "timoshenko cowper"),
    "solid_axial_modes": ("exact", "blevins"),
    "solid_constrained_thermal_and_swelling": ("exact", "boley timoshenko"),
    "solid_large_with_poisson": ("exact", "bonet"),
    "solid_pure_shear": ("exact", "timoshenko"),
    "solid_self_weight": ("exact", "timoshenko"),
    "solid_spring_and_displacement": ("exact", "timoshenko"),
    "incompressible_tube": ("exact", "timoshenko"),
    "large_stretch": ("exact", "bonet"),
    "creeping_tube": ("exact", "lee_radok timoshenko"),
    "held_bar": ("exact", "lee_radok"),
    "polymer_dma": ("exact", "ferry park_schapery"),
    "cooled_film": ("exact", "morland wlf"),
    # transport, reactions and columns
    "thiele_sphere": ("exact", "thiele bird"),
    "ogata_banks": ("exact", "ogata"),
    "taylor_aris": ("exact", "taylor aris"),
    "prater": ("exact", "prater"),
    "double_layer": ("exact", "gouy chapman"),
    "fisher_wave": ("exact", "ablowitz"),
    "species_danckwerts_reactor": ("exact", "danckwerts wehner"),
    "species_flux_and_transfer": ("exact", "crank bird"),
    "species_two_species_reaction": ("exact", "thiele bird"),
    "nernst_planck_drift": ("exact", "newman"),
    "solved_flow_graetz_species": ("exact", "shah_circular"),
    "pde_transient_convection": ("exact", "ogata vangenuchten"),
    "linear_ldf_column": ("exact", "anzelius ruthven"),
    "langmuir_column": ("exact", "hall glueckauf"),
    "bed_freundlich_and_dispersion": ("exact", "hall vangenuchten"),
    "bed_freundlich_feed": ("exact", "hall ruthven"),
    "frank_kamenetskii": ("exact", "frank_kamenetskii"),
    "adiabatic_cure": ("program", "kamal scipy"),
    "adsorption_heat": ("exact", "ruthven"),
    "stirred_jar": ("exact", "crank"),
    "porous_column_linear": ("exact", "rosen"),
    "porous_column_langmuir": ("program", "cadet"),
    "porous_column_two_solutes": ("program", "cadet"),
    "porous_column_displacement": ("exact", "helfferich myers"),
    "porous_column_freundlich": ("program", "burkhardt"),
    "trace_jar_freundlich": ("program", "ruthven scipy"),
    "steep_jar_surface_diffusion": ("program", "ruthven scipy"),
    "isotherm_columns": ("exact", "hall ruthven"),
    "isotherm_fit": ("benchmark", "nist bates_watts"),
    "units": ("exact", "codata"),
    # light
    "beam_slab": ("exact", "swinehart"),
    "beam_oblique": ("exact", "swinehart"),
    "beam_gaussian_axi": ("exact", "swinehart siegman"),
    "beam_point_source": ("exact", "swinehart modest"),
    "beam_heating_steady": ("exact", "swinehart carslaw"),
    "beam_heating_transient": ("exact", "carslaw jaime"),
    "beam_gaussian_spot": ("exact", "lax"),
    "beam_self_heating": ("program", "scipy"),
    "beam_options": ("exact", "swinehart codata"),
    "beam_shadow": ("exact", "swinehart"),
    "beam_direct_heating": ("exact", "carslaw lax"),
    "beam_opaque_surface": ("exact", "swinehart carslaw"),
    "beam_dose": ("exact", "jacobs born_wolf"),
    "photobleach_front": ("exact", "wegscheider glasser terrones"),
    "photobleach_background": ("program", "warren scipy"),
    "photocure_depth": ("exact", "jacobs kolibaba jakubiak lee"),
    "photocure_film_heat": ("program", "scipy"),
    "diffuse_slab": ("exact", "haskell"),
    "diffuse_surface": ("exact", "haskell"),
    "diffuse_layers": ("exact", "haskell"),
    "diffuse_point_source": ("exact", "haskell"),
    "diffuse_marshak": ("exact", "modest fluent"),
    "diffuse_beam_source": ("exact", "farrell haskell"),
    "diffuse_emission": ("exact", "modest fluent"),
    # radiation between surfaces, and waves
    "radiating_cylinders": ("exact", "incropera modest"),
    "radiation_shield": ("exact", "incropera modest"),
    "radiating_plates": ("exact", "modest"),
    "radiation_bands": ("exact", "incropera modest"),
    "radiation_cooling": ("exact", "incropera"),
    "mirror_groove": ("exact", "sparrow_1965 sparrow_1962 modest"),
    "mirror_tube": ("exact", "howell_siegel modest"),
    "wave_slab": ("exact", "born_wolf"),
    "wave_stack_oblique": ("exact", "born_wolf"),
    "wave_microwave_slab": ("exact", "metaxas born_wolf"),
    "wave_heating_feedback": ("program", "scipy"),
}


def kind(name):
    return ABOUT[name][0]


def keys(name):
    return ABOUT[name][1].split()


def citations(name):
    """The works behind one case, written out."""
    return [SOURCES[k] for k in keys(name)]
