import pathlib
here: pathlib.Path = pathlib.Path(__file__).parent

if __name__ == "__main__":
    import os
    os.chdir(here.parent.parent)

import re
import ast
import copy
import json
import utils
import bw2io
import bw2data
import link
import datetime
import pandas as pd
from ast import literal_eval
from functools import partial
from lcia import (import_SimaPro_LCIA_methods,
                  import_XML_LCIA_methods,
                  register_biosphere,
                  register_SimaPro_LCIA_methods,
                  register_XML_LCIA_methods,
                  write_biosphere_flows_and_method_names_to_XLSX)

from lci import (unregionalize_biosphere,
                 import_SimaPro_LCI_inventories,
                 import_XML_LCI_inventories,
                 migrate_from_excel_file,
                 # migrate_from_json_file,
                 create_XML_biosphere_from_elmentary_exchanges_file,
                 create_XML_biosphere_from_LCI,
                 create_structured_migration_dictionary_from_excel,
                 select_inventory_using_regex)

from harmonization import (# create_harmonized_biosphere_migration,
                           elementary_flows_that_are_not_used_in_XML_methods)

from activity_harmonization import (ActivityHarmonization,
                                    ActivityDefinition)

from correspondence.correspondence import Correspondence

from utils import (change_brightway_project_directory,
                   change_database_name)

import helper as hp

if __name__ == "__main__":
    import os
    os.chdir(here)

import randonneur as rn
from build_randonneur_mapping_tech import build_datapackage_tech, write_outputs_tech
from build_randonneur_mapping_bio import build_datapackage_bio, write_outputs_bio

from calculation_impacts import calculate_all_impacts
from extraction_cf import extract_characterization_factors

#%% File- and folderpaths, key variables

# LCI and LCIA data
LCI_ecoinvent_simapro_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "ECO_fromSimaPro"
LCI_ecoinvent_xml_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "ECO_fromXML"
LCI_ecoinvent_xml_data_folderpath_temp: pathlib.Path = LCI_ecoinvent_xml_folderpath / "ecoinvent 3.11_cutoff_ecoSpold02"
LCI_ecoinvent_xml_data_folderpath: pathlib.Path = LCI_ecoinvent_xml_folderpath / "ecoinvent 3.11_cutoff_ecoSpold02"
LCI_ecoinvent_xml_datasets_folderpath_temp: pathlib.Path = LCI_ecoinvent_xml_data_folderpath_temp / "datasets"
LCI_ecoinvent_xml_datasets_folderpath: pathlib.Path = LCI_ecoinvent_xml_data_folderpath / "datasets"
LCI_agribalyse_simapro_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "AGB_fromSimaPro"
LCI_ecoinvent_openlca_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "ECO_fromOpenLCA"
LCI_agrifootprint_simapro_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "AGF_fromSimaPro"
LCI_wfldb_simapro_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "WFLDB_fromSimaPro"
LCI_salca_simapro_folderpath: pathlib.Path = here.parent.parent / "data" / "lci" / "SALCA_fromSimaPro"
LCIA_SimaPro_CSV_folderpath: pathlib.Path = here.parent.parent / "data" / "lcia" / "fromSimaPro"
LCIA_XML_folderpath_temp: pathlib.Path = here.parent.parent / "data" / "lcia" / "fromXML" / "ecoinvent 3.11_LCIA_implementation"
LCIA_XML_folderpath: pathlib.Path = here.parent.parent / "data" / "lcia" / "fromXML" / "ecoinvent 3.11_LCIA_implementation"
LCIA_XML_filename_temp: str = "LCIA Implementation 3.11.xlsx"
LCIA_XML_filename: str = "LCIA Implementation 3.11.xlsx"
LCIA_XML_filepath_temp: pathlib.Path = LCIA_XML_folderpath_temp / LCIA_XML_filename_temp
LCIA_XML_filepath: pathlib.Path = LCIA_XML_folderpath / LCIA_XML_filename
LCIA_XML_sheetname: str = "CFs"
LCIA_XML_elementary_exchanges_filename: str = "ElementaryExchanges.xml"
LCIA_XML_elementary_exchanges_filepath_temp: pathlib.Path = LCI_ecoinvent_xml_data_folderpath_temp / "MasterData" / LCIA_XML_elementary_exchanges_filename
LCIA_XML_elementary_exchanges_filepath: pathlib.Path = LCI_ecoinvent_xml_data_folderpath / "MasterData" / LCIA_XML_elementary_exchanges_filename
LCIA_openlca_CSV_folderpath: pathlib.Path = here.parent.parent / "data" / "lcia" / "fromOpenLCA"

# Generic and Brightway
if bw2data.__version__[0] >= 4:
    project_path: pathlib.Path = here.parent.parent.parent  / "projects"
else:
    project_path: pathlib.Path = here.parent.parent.parent / "projects"

start_time: datetime.datetime = datetime.datetime.now()
project_path.mkdir(exist_ok = True)
project_name: str = "Brightway paper v2.8"
# project_name: str = "openLCA test XML methods"

# Correspondence files
folderpath_correspondence_files: pathlib.Path = here.parent / "correspondence" / "data"

#%% Change brightway project directory and setup project
change_brightway_project_directory(project_path)

bw2data.projects.set_current("Brightway_paper_default")
bw2data.projects.copy_project(
    new_name = project_name,
    switch = False
)

# If project already exists, raise error
if project_name in bw2data.projects:
    raise ValueError("Project '{}' already exists and does not need any setup.".format(project_name))
    bw2data.projects.delete_project(name = project_name, delete_dir = True)

# Set project
bw2data.projects.set_current(project_name)


#%% File- and folderpaths

# Setup output path
output_path: pathlib.Path = pathlib.Path(bw2data.projects.output_dir)

# Migration
filename_biosphere_migration_excel_data: str = "biosphere_migration.xlsx"
filename_biosphere_migration_json_data: str = "biosphere_migration.json"
filepath_biosphere_migration_excel_data: pathlib.Path = output_path / filename_biosphere_migration_excel_data
filepath_biosphere_migration_json_data: pathlib.Path = output_path / filename_biosphere_migration_json_data
filepath_AGB_background_ei_migration_data: pathlib.Path = output_path / "AGB_background_ei_migration_data.json"
filepath_WFLDB_background_ei_migration_data: pathlib.Path = output_path / "WFLDB_background_ei_migration_data.json"
filepath_SALCA_background_ei_migration_data: pathlib.Path = output_path / "SALCA_background_ei_migration_data.json"
filepath_AGF_background_ei_migration_data: pathlib.Path = output_path / "AGF_background_ei_migration_data.json"

# Logs
filename_biosphere_flows_not_specified_in_XML_methods: str = "biosphere_flows_not_specified_in_LCIA_methods_from_XML.xlsx"

# Other
filename_SBERT_biosphere_names_validated: str = "manually_checked_SBERT_biosphere_names_corrected_v2.xlsx"
filename_agribalyse_custom_mapping_harmonization: str = "custom_mapping_harmonization_AGB_v311.xlsx"
filename_wfldb_custom_mapping_harmonization: str = "custom_mapping_harmonization_WFLDB_v311.xlsx"
filename_salca_custom_mapping_harmonization: str = "custom_mapping_harmonization_SALCA_v311.xlsx"
filename_agrifootprint_custom_mapping_harmonization: str = "custom_mapping_harmonization_AGF_v311.xlsx"

#%% Defaults for key variables
biosphere_db_name_simapro: str = "biosphere3 - from SimaPro"
biosphere_db_name_xml: str = "biosphere3 - from XML"
biosphere_db_name_openlca: str = "biosphere3 - from openLCA"
unlinked_biosphere_db_name: str = biosphere_db_name_simapro + " - unlinked"

ecoinvent_db_name_simapro: str = "ecoinvent v3.11 Cut-off - SimaPro - regionalized"
ecoinvent_db_name_simapro_unreg: str = "ecoinvent v3.11 Cut-off - SimaPro - unregionalized"
ecoinvent_db_name_xml: str = "ecoinvent v3.11 Cut-off - XML - unregionalized"
ecoinvent_db_name_xml_migrated: str = "ecoinvent v3.11 Cut-off - XML - unregionalized (migrated to SimaPro biosphere)"
ecoinvent_db_name_openlca: str = "ecoinvent v3.11 Cut-off - OpenLCA - unregionalized"

agribalyse_db_name_simapro: str = "Agribalyse v3.2 - SimaPro - unregionalized (SimaPro background ecoinvent v3.9.1)"
agribalyse_db_name_updated_simapro: str = "Agribalyse v3.2 - SimaPro  - unregionalized (XML background ecoinvent v3.11)"

agrifootprint_db_name_simapro: str = "AgriFootprint v7.0.1 - SimaPro - unregionalized (SimaPro background ecoinvent v3.10.1)"
agrifootprint_db_name_updated_simapro: str = "AgriFootprint v7.0.1 - SimaPro - unregionalized (XML background ecoinvent v3.11)"

wfldb_db_name_simapro: str = "World Food LCA Database v3.5 - SimaPro - unregionalized (SimaPro background ecoinvent v3.5)"
wfldb_db_name_updated_simapro: str = "World Food LCA Database v3.5 - SimaPro - unregionalized (XML background ecoinvent v3.11)"

salca_db_name_simapro: str = "SALCA Database v3.11 - SimaPro - unregionalized (SimaPro background ecoinvent v3.11)"
salca_db_name_updated_simapro: str = "SALCA Database v3.11 - SimaPro - unregionalized (XML background ecoinvent v3.11)"


#%% Import SimaPro LCIA methods and create SimaPro biosphere database
methods: list[dict] = import_SimaPro_LCIA_methods(path_to_SimaPro_CSV_LCIA_files = LCIA_SimaPro_CSV_folderpath,
                                                  encoding = "latin-1",
                                                  delimiter = "\t",
                                                  verbose = True)

# Delete biosphere database if already existing
if biosphere_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + biosphere_db_name_simapro)
    del bw2data.databases[biosphere_db_name_simapro]

register_biosphere(Brightway_project_name = project_name,
                   BRIGHTWAY2_DIR = project_path,
                   biosphere_db_name = biosphere_db_name_simapro,
                   imported_methods = methods,
                   verbose = True)

register_SimaPro_LCIA_methods(imported_methods = methods,
                              biosphere_db_name = biosphere_db_name_simapro,
                              Brightway_project_name = project_name,
                              BRIGHTWAY2_DIR = project_path,
                              logs_output_path = output_path,
                              verbose = True)

write_biosphere_flows_and_method_names_to_XLSX(biosphere_db_name = biosphere_db_name_simapro,
                                               output_path = output_path,
                                               verbose = True)

# Free up memory
del methods


#%% Custom function to extract the LCI exchanges from a LCI importer object

def _factorize(M):
    """Return a solve(rhs) function for a sparse matrix M (rhs may be 2D)."""
    try:
        from pypardiso import factorized
        return factorized(M.tocsr()), "pypardiso"
    except ImportError:
        from scipy.sparse.linalg import splu
        return splu(M.tocsc()).solve, "SuperLU"


def extract_LCI_exchanges(acts: list, db_name: str, chunk_size: int = 500,
                          verbose: bool = True) -> pd.DataFrame:
    """Per biosphere flow: number of activities with non-zero inventory and
    sum of inventory over all activities in `acts`.

    Uses forward solves (one per activity) or adjoint solves (one per
    biosphere flow), whichever needs fewer.
    """
    from time import perf_counter

    import numpy as np
    import pandas as pd
    import bw2calc
    
    if verbose:
        print(db_name)
    
    UNIT_CONVERSIONS: dict[str, float] = {
        "kilogram": 1, "kilowatt hour": 1 / 3.6, "megajoule": 1, "kilometer": 0.001,
        "meter": 1, "kilometer-year": 0.001, "meter-year": 1, "square meter-year": 1,
        "cubic meter-year": 1, "guest night": 1, "guestnight": 1, "unit": 1,
        "hour": 1 / 60, "minutes": 1, "hectare": 0.0001, "square meter": 1,
        "cubic meter": 0.001, "litre": 1, "person kilometer": 1, "ton kilometer": 1,
        "kilogram day": 1,
    }
    
    t0 = perf_counter()
    log = (lambda msg: print(f"[{perf_counter() - t0:7.1f} s] {msg}")) if verbose else (lambda msg: None)

    act_db = acts[0].key[0]

    # Matrices (no LCIA needed)
    lca = bw2calc.LCA({acts[0].key: 1})
    lca.load_lci_data()
    A = lca.technosphere_matrix
    B = lca.biosphere_matrix.tocsr()
    n_prod, n_bio = A.shape[0], B.shape[0]
    log(f"Matrices loaded: {n_prod} products, {n_bio} biosphere flows")

    n_acts = len(acts)
    rows = np.fromiter((lca.product_dict[a.key] for a in acts), dtype=np.int64, count=n_acts)
    factors = np.fromiter((UNIT_CONVERSIONS[a["unit"]] for a in acts), dtype=np.float64, count=n_acts)
    log(f"Demand set up for {n_acts} activities")

    # Biosphere flows with at least one direct exchange; all others are always zero
    active_bio = np.flatnonzero(np.diff(B.indptr))
    use_adjoint = active_bio.size < n_acts

    counts = np.zeros(n_bio, dtype=np.int64)
    sums = np.zeros(n_bio, dtype=np.float64)

    if use_adjoint:
        # G[j, i] = f_i * y_j[r_i], with A^T y_j = b_j^T  -> one solve per flow
        solve, solver = _factorize(A.T)
        log(f"Factorized A^T with {solver}; adjoint mode, {active_bio.size} solves")
        for start in range(0, active_bio.size, chunk_size):
            c = active_bio[start:start + chunk_size]
            Y = solve(B[c].T.toarray())          # (n_prod, k)
            Gc = Y[rows, :].T * factors          # (k, n_acts)
            counts[c] = np.count_nonzero(Gc, axis=1)
            sums[c] = Gc.sum(axis=1)
            log(f"  flows {start + c.size}/{active_bio.size}")
    else:
        # G = B X, with A X = D  -> one solve per activity
        solve, solver = _factorize(A)
        log(f"Factorized A with {solver}; forward mode, {n_acts} solves")
        for start in range(0, n_acts, chunk_size):
            r = rows[start:start + chunk_size]
            k = r.size
            D = np.zeros((n_prod, k), dtype=np.float64, order="F")
            D[r, np.arange(k)] = factors[start:start + k]
            G = B @ solve(D)                     # (n_bio, k)
            counts += np.count_nonzero(G, axis=1)
            sums += G.sum(axis=1)
            log(f"  activities {start + k}/{n_acts}")

    # Output
    idx = np.flatnonzero(counts)
    rev_bio = {v: k for k, v in lca.biosphere_dict.items()}
    flow_keys = [rev_bio[i] for i in idx]
    log("Done")

    return pd.DataFrame({
        "Activity_database": act_db,
        "Flow_database": [k[0] for k in flow_keys],
        "Flow_code": [k[1] for k in flow_keys],
        "Number_of_activities_that_use_this_flow": counts[idx],
        "Database_emission_sum": sums[idx],
    })




#%% Import the original ecoinvent database extract from SimaPro
original_ecoinvent_db_simapro: bw2io.importers.base_lci.LCIImporter = import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_ecoinvent_simapro_folderpath / "ECO.CSV"],
                                                                                                     db_name = ecoinvent_db_name_simapro,
                                                                                                     encoding = "latin-1",
                                                                                                     delimiter = "\t",
                                                                                                     verbose = True)

original_ecoinvent_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                                     excel_migration_filepath = LCI_ecoinvent_simapro_folderpath / "custom_migration_ECO.xlsx",
                                                     migrate_activities = False,
                                                     migrate_exchanges = True),
                                             verbose = True)

# Remove linking
original_ecoinvent_db_simapro.apply_strategy(partial(link.remove_linking,
                                                     production_exchanges = True,
                                                     substitution_exchanges = True,
                                                     technosphere_exchanges = True,
                                                     biosphere_exchanges = True))

print("\n------- Statistics")
original_ecoinvent_db_simapro.statistics()


#%% Patterns to identify inventories from different databases

# Specific patterns that are used to identify SALCA inventories
SALCA_patterns: list[str] = ["SALCA"]

# Specific patterns that are used to identify WFLDB inventories
WFLDB_patterns: list[str] = ["WFLDB", # because why not finding WFLDB inventories in SALCA/ecoinvent?
                             "Diesel combustion, in tractor/kg/", # Specific SALCA inventory that we need since it is internally referred to
                             "Shed, large, wood, non-insulated, fire-unprotected, at farm/m2/" # Specific SALCA inventory that we need since it is internally referred to
                             ]

#%% Import regionalized ecoinvent LCI database from SimaPro
ecoinvent_db_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(ecoinvent_db_name_simapro)
ecoinvent_db_simapro.data: list[dict] = select_inventory_using_regex(db_var = copy.deepcopy(original_ecoinvent_db_simapro.data),
                                                                     exclude = True,
                                                                     include = False,
                                                                     patterns = SALCA_patterns + WFLDB_patterns,
                                                                     case_sensitive = True)
ecoinvent_db_simapro.apply_strategy(partial(change_database_name,
                                            new_db_name = ecoinvent_db_name_simapro,
                                            ))         

ecoinvent_db_simapro.apply_strategy(partial(link.link_activities_internally,
                                            production_exchanges = True,
                                            substitution_exchanges = True,
                                            technosphere_exchanges = True,
                                            relink = False,
                                            strip = True,
                                            case_insensitive = True,
                                            remove_special_characters = False,
                                            verbose = True), verbose = True)    

# Link biosphere flows
ecoinvent_db_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                            biosphere_db_name = biosphere_db_name_simapro,
                                            biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                            other_biosphere_databases = None,
                                            linking_order = None,
                                            relink = False,
                                            strip = True,
                                            case_insensitive = True,
                                            remove_special_characters = False,
                                            verbose = True), verbose = True)

print("\n------- Statistics")
ecoinvent_db_simapro.statistics()

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = ecoinvent_db_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)

# Delete ecoinvent database if already existing
if ecoinvent_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + ecoinvent_db_name_simapro)
    del bw2data.databases[ecoinvent_db_name_simapro]

# Write database
print("\n------- Write database: " + ecoinvent_db_name_simapro)
ecoinvent_db_simapro.write_database()


#%% Import unregionalized ecoinvent LCI database from SimaPro
ecoinvent_db_simapro_unreg: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(ecoinvent_db_name_simapro_unreg)
ecoinvent_db_simapro_unreg.data = copy.deepcopy(ecoinvent_db_simapro.data)
ecoinvent_db_simapro_unreg.apply_strategy(partial(change_database_name,
                                                  new_db_name = ecoinvent_db_name_simapro_unreg,
                                                  ))
ecoinvent_db_simapro_unreg.apply_strategy(unregionalize_biosphere)

ecoinvent_db_simapro_unreg.apply_strategy(partial(link.remove_linking,
                                                  production_exchanges = True,
                                                  substitution_exchanges = True,
                                                  technosphere_exchanges = True,
                                                  biosphere_exchanges = True))

ecoinvent_db_simapro_unreg.apply_strategy(partial(link.link_activities_internally,
                                                  production_exchanges = True,
                                                  substitution_exchanges = True,
                                                  technosphere_exchanges = True,
                                                  relink = False,
                                                  strip = True,
                                                  case_insensitive = True,
                                                  remove_special_characters = False,
                                                  verbose = True), verbose = True)    

ecoinvent_db_simapro_unreg.apply_strategy(partial(link.link_biosphere_flows_externally,
                                                  biosphere_db_name = biosphere_db_name_simapro,
                                                  biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                                  other_biosphere_databases = None,
                                                  linking_order = None,
                                                  relink = False,
                                                  strip = True,
                                                  case_insensitive = True,
                                                  remove_special_characters = False,
                                                  verbose = True), verbose = True)

print("\n------- Statistics")
ecoinvent_db_simapro_unreg.statistics()

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = ecoinvent_db_simapro_unreg,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)

# Delete ecoinvent database if already existing
if ecoinvent_db_name_simapro_unreg in bw2data.databases:
    print("\n------- Delete database: " + ecoinvent_db_name_simapro_unreg)
    del bw2data.databases[ecoinvent_db_name_simapro_unreg]

# Write database
print("\n------- Write database: " + ecoinvent_db_name_simapro_unreg)
ecoinvent_db_simapro_unreg.write_database()


#%% Import WFLDB LCI database from SimaPro
wfldb_db_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(wfldb_db_name_simapro)
wfldb_db_simapro.data: list[dict] = select_inventory_using_regex(db_var = copy.deepcopy(original_ecoinvent_db_simapro.data),
                                                                 exclude = False,
                                                                 include = True,
                                                                 patterns = WFLDB_patterns,
                                                                 case_sensitive = True)

wfldb_db_simapro.data += import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_wfldb_simapro_folderpath / "WFLDB.CSV"],
                                                        db_name = wfldb_db_name_simapro,
                                                        encoding = "latin-1",
                                                        delimiter = "\t",
                                                        verbose = True)

wfldb_db_simapro.apply_strategy(partial(change_database_name,
                                        new_db_name = wfldb_db_name_simapro,
                                        ))

wfldb_db_simapro.apply_strategy(unregionalize_biosphere)

wfldb_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                        excel_migration_filepath = LCI_wfldb_simapro_folderpath / "custom_migration_WFLDB.xlsx",
                                        migrate_activities = False,
                                        migrate_exchanges = True),
                                verbose = True)

wfldb_db_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                        biosphere_db_name = biosphere_db_name_simapro,
                                        biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                        other_biosphere_databases = None,
                                        linking_order = None,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

wfldb_db_simapro.apply_strategy(partial(link.link_activities_internally,
                                        production_exchanges = True,
                                        substitution_exchanges = True,
                                        technosphere_exchanges = True,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

wfldb_db_simapro.apply_strategy(partial(link.link_activities_externally,
                                        link_to_databases = (ecoinvent_db_name_simapro_unreg,),
                                        link_production_exchanges = False,
                                        link_substitution_exchanges = False,
                                        link_technosphere_exchanges = True,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

print("\n------- Statistics")
wfldb_db_simapro.statistics()

# wfldb_db_simapro.write_excel(only_unlinked = True)
# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = wfldb_db_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)
print("\n------- Statistics")
wfldb_db_simapro.statistics()

# Delete wfldb database if already existing
if wfldb_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + wfldb_db_name_simapro)
    del bw2data.databases[wfldb_db_name_simapro]

# Write database
print("\n------- Write database: " + wfldb_db_name_simapro)
wfldb_db_simapro.write_database()

# Free up memory
del wfldb_db_simapro

#%% Import SALCA LCI database from SimaPro
salca_db_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(salca_db_name_simapro)
salca_db_simapro.data: list[dict] = select_inventory_using_regex(db_var = copy.deepcopy(original_ecoinvent_db_simapro.data),
                                                                 exclude = False,
                                                                 include = True,
                                                                 patterns = SALCA_patterns,
                                                                 case_sensitive = True)
salca_db_simapro.apply_strategy(partial(change_database_name,
                                        new_db_name = salca_db_name_simapro,
                                        ))

salca_db_simapro.apply_strategy(unregionalize_biosphere)

salca_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                        excel_migration_filepath = LCI_salca_simapro_folderpath / "custom_migration_SALCA.xlsx",
                                        migrate_activities = False,
                                        migrate_exchanges = True),
                                verbose = True)

salca_db_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                        biosphere_db_name = biosphere_db_name_simapro,
                                        biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                        other_biosphere_databases = None,
                                        linking_order = None,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

salca_db_simapro.apply_strategy(partial(link.link_activities_internally,
                                        production_exchanges = True,
                                        substitution_exchanges = True,
                                        technosphere_exchanges = True,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True) 

salca_db_simapro.apply_strategy(partial(link.link_activities_externally,
                                        link_to_databases = (ecoinvent_db_name_simapro_unreg, wfldb_db_name_simapro),
                                        link_production_exchanges = False,
                                        link_substitution_exchanges = False,
                                        link_technosphere_exchanges = True,
                                        relink = False,
                                        strip = True,
                                        case_insensitive = True,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

print("\n------- Statistics")
salca_db_simapro.statistics()
# salca_db_simapro.write_excel(only_unlinked = True)

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = salca_db_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)

# Delete ecoinvent database if already existing
if salca_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + salca_db_name_simapro)
    del bw2data.databases[salca_db_name_simapro]

# Write database
print("\n------- Write database: " + salca_db_name_simapro)
salca_db_simapro.write_database()

# Free up memory
del salca_db_simapro


#%% Import Agribalyse LCI database from SimaPro
agribalyse_db_simapro: bw2io.importers.base_lci.LCIImporter = import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_agribalyse_simapro_folderpath / "AGB.CSV"],
                                                                                             db_name = agribalyse_db_name_simapro,
                                                                                             encoding = "latin-1",
                                                                                             delimiter = "\t",
                                                                                             verbose = True)
agribalyse_db_simapro.apply_strategy(unregionalize_biosphere)

agribalyse_db_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                             biosphere_db_name = biosphere_db_name_simapro,
                                             biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                             other_biosphere_databases = None,
                                             linking_order = None,
                                             relink = False,
                                             strip = True,
                                             case_insensitive = True,
                                             remove_special_characters = False,
                                             verbose = True), verbose = True)

agribalyse_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                             excel_migration_filepath = LCI_agribalyse_simapro_folderpath / "custom_migration_AGB.xlsx",
                                             migrate_activities = False,
                                             migrate_exchanges = True),
                                    verbose = True)

agribalyse_db_simapro.apply_strategy(partial(link.link_activities_internally,
                                             production_exchanges = True,
                                             substitution_exchanges = True,
                                             technosphere_exchanges = True,
                                             relink = False,
                                             strip = True,
                                             case_insensitive = True,
                                             remove_special_characters = False,
                                             verbose = True), verbose = True)

print("\n------- Statistics")
agribalyse_db_simapro.statistics()

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = agribalyse_db_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)
print("\n------- Statistics")
agribalyse_db_simapro.statistics()

# Delete agribalyse database if already existing
if agribalyse_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + agribalyse_db_name_simapro)
    del bw2data.databases[agribalyse_db_name_simapro]

# Write database
print("\n------- Write database: " + agribalyse_db_name_simapro)
agribalyse_db_simapro.write_database()

# Free up memory
del agribalyse_db_simapro


#%% Import AgriFootprint LCI database from SimaPro
agrifootprint_db_simapro: bw2io.importers.base_lci.LCIImporter = import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_agrifootprint_simapro_folderpath / "AGF.CSV"],
                                                                                                db_name = agrifootprint_db_name_simapro,
                                                                                                encoding = "latin-1",
                                                                                                delimiter = "\t",
                                                                                                verbose = True)
agrifootprint_db_simapro.apply_strategy(unregionalize_biosphere)

agrifootprint_db_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                                biosphere_db_name = biosphere_db_name_simapro,
                                                biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                                other_biosphere_databases = None,
                                                linking_order = None,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

agrifootprint_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                                excel_migration_filepath = LCI_agrifootprint_simapro_folderpath / "custom_migration_AGF_technosphere.xlsx",
                                                migrate_activities = False,
                                                migrate_exchanges = True),
                                        verbose = True)

agrifootprint_db_simapro.apply_strategy(partial(migrate_from_excel_file,
                                                excel_migration_filepath = LCI_agrifootprint_simapro_folderpath / "custom_migration_AGF_substitution.xlsx",
                                                migrate_activities = False,
                                                migrate_exchanges = True),
                                        verbose = True)

agrifootprint_db_simapro.apply_strategy(partial(link.link_activities_internally,
                                                production_exchanges = True,
                                                substitution_exchanges = True,
                                                technosphere_exchanges = True,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

print("\n------- Statistics")
agrifootprint_db_simapro.statistics()

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = agrifootprint_db_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)
print("\n------- Statistics")
agrifootprint_db_simapro.statistics()

# Delete agrifootprint database if already existing
if agrifootprint_db_name_simapro in bw2data.databases:
    print("\n------- Delete database: " + agrifootprint_db_name_simapro)
    del bw2data.databases[agrifootprint_db_name_simapro]

# Write database
print("\n------- Write database: " + agrifootprint_db_name_simapro)
agrifootprint_db_simapro.write_database()

# Free up memory
del agrifootprint_db_simapro



#%% Extract the SimaPro biosphere

# Create the biosphere from registered biosphere databases (here from SimaPro)
biosphere_flows_from_SimaPro: list[dict] = [dict(m) for m in bw2data.Database(biosphere_db_name_simapro)] + [dict(m) for m in bw2data.Database(unlinked_biosphere_db_name)]

# Write Excel files
flows_in_ecoinvent_simapro: dict = {exc["input"]: exc for m in ecoinvent_db_simapro for exc in m["exchanges"] if exc["type"] == "biosphere"}
characterized_flows_simapro: dict = {}

for m in bw2data.methods:
    for n in bw2data.Method(m).load():
        characterized_flows_simapro[n[0]]: float = n[1]

# Initialize variables
biosphere_from_SimaPro: dict = {}
df_biosphere_from_SimaPro: list[dict] = []

# Loop through each potential flow
for m in biosphere_flows_from_SimaPro:
    
    ID: tuple[str, str] = (m["database"], m["code"])
    in_ecoinvent_database: bool = flows_in_ecoinvent_simapro.get(ID) is not None
    is_characterized: bool = characterized_flows_simapro.get(ID) is not None
    
    if ID not in biosphere_from_SimaPro:
        biosphere_from_SimaPro[ID] = True
        df_biosphere_from_SimaPro += [{**m,
                                       "is_characterized_in_at_least_one_LCIA_method": is_characterized,
                                       "is_used_in_ecoinvent_database": in_ecoinvent_database}]

# Create and write dataframe
df_biosphere_flows_from_SimaPro: pd.DataFrame = pd.DataFrame(df_biosphere_from_SimaPro)
df_biosphere_flows_from_SimaPro.to_excel(output_path / "biosphere_flows_from_SimaPro.xlsx")



#%% Import openLCA LCIA methods and create openLCA biosphere database
methods: list[dict] = import_SimaPro_LCIA_methods(path_to_SimaPro_CSV_LCIA_files = LCIA_openlca_CSV_folderpath,
                                                  encoding = "latin-1",
                                                  delimiter = ";",
                                                  verbose = True)

# aaa = [(m["name"], db_name, bio_id, cf) for m in methods for (db_name, bio_id), cf in bw2data.Method(m["name"]).load() if "SimaPro" in db_name]

# Delete biosphere database if already existing
if biosphere_db_name_openlca in bw2data.databases:
    print("\n------- Delete database: " + biosphere_db_name_openlca)
    del bw2data.databases[biosphere_db_name_openlca]

methods_copy = copy.deepcopy(bw2data.methods)
for method in methods_copy:
    if "openLCA" in method[0]:
        del bw2data.methods[method]

register_biosphere(Brightway_project_name = project_name,
                   BRIGHTWAY2_DIR = project_path,
                   biosphere_db_name = biosphere_db_name_openlca,
                   imported_methods = methods,
                   verbose = True)

register_SimaPro_LCIA_methods(imported_methods = methods,
                              biosphere_db_name = biosphere_db_name_openlca,
                              Brightway_project_name = project_name,
                              BRIGHTWAY2_DIR = project_path,
                              logs_output_path = output_path,
                              append_missing_regionalized_flows = False,
                              verbose = True)

write_biosphere_flows_and_method_names_to_XLSX(biosphere_db_name = biosphere_db_name_openlca,
                                               output_path = output_path,
                                               verbose = True)

# Free up memory
del methods



#%% Import ecoinvent LCI database from openLCA
ecoinvent_db_openlca: bw2io.importers.base_lci.LCIImporter = import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_ecoinvent_openlca_folderpath / "ECO.CSV"],
                                                                                            db_name = ecoinvent_db_name_openlca,
                                                                                            encoding = "latin-1",
                                                                                            delimiter = ";",
                                                                                            verbose = True)

custom_ExchangeLinker = bw2io.utils.ExchangeLinker

ecoinvent_db_openlca = bw2io.utils.ExchangeLinker.link_iterable_by_fields(ecoinvent_db_openlca,
                                                            other = (m for m in bw2data.Database(biosphere_db_name_openlca)),
                                                            fields = ("name", "top_category", "sub_category", "location", "unit"),
                                                            internal = False,
                                                            kind = {"biosphere"},
                                                            relink = False
                                                            )

ecoinvent_db_openlca.apply_strategy(partial(link.link_activities_internally,
                                             production_exchanges = True,
                                             substitution_exchanges = True,
                                             technosphere_exchanges = True,
                                             relink = False,
                                             strip = True,
                                             case_insensitive = True,
                                             remove_special_characters = False,
                                             verbose = True), verbose = True)

print("\n------- Statistics")
ecoinvent_db_openlca.statistics()

# Write unlinked flows to excel
ecoinvent_db_openlca.write_excel(only_unlinked = True)

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = ecoinvent_db_openlca,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_openlca,
                                               verbose = True)
print("\n------- Statistics")
ecoinvent_db_openlca.statistics()

# Delete ecoinvent database if already existing
if ecoinvent_db_name_openlca in bw2data.databases:
    print("\n------- Delete database: " + ecoinvent_db_name_openlca)
    del bw2data.databases[ecoinvent_db_name_openlca]

# Write database
print("\n------- Write database: " + ecoinvent_db_name_openlca)
ecoinvent_db_openlca.write_database()


#%% Extract the openLCA biosphere

# Create the biosphere from registered biosphere databases (here from SimaPro)
biosphere_flows_from_openLCA: list[dict] = [dict(m) for m in bw2data.Database(biosphere_db_name_openlca)] + [dict(m) for m in bw2data.Database(unlinked_biosphere_db_name)]

# Write Excel files
flows_in_ecoinvent_openlca: dict = {exc["input"]: exc for m in ecoinvent_db_openlca for exc in m["exchanges"] if exc["type"] == "biosphere"}
characterized_flows_openlca: dict = {}

for m in bw2data.methods:
    for n in bw2data.Method(m).load():
        characterized_flows_openlca[n[0]]: float = n[1]

# Initialize variables
biosphere_from_openLCA: dict = {}
df_biosphere_from_openLCA: list[dict] = []

# Loop through each potential flow
for m in biosphere_flows_from_openLCA:
    
    ID: tuple[str, str] = (m["database"], m["code"])
    in_ecoinvent_database: bool = flows_in_ecoinvent_openlca.get(ID) is not None
    is_characterized: bool = characterized_flows_openlca.get(ID) is not None
    
    if ID not in biosphere_from_openLCA:
        biosphere_from_openLCA[ID] = True
        df_biosphere_from_openLCA += [{**m,
                                       "is_characterized_in_at_least_one_LCIA_method": is_characterized,
                                       "is_used_in_ecoinvent_database": in_ecoinvent_database}]

# Create and write dataframe
df_biosphere_flows_from_openLCA: pd.DataFrame = pd.DataFrame(df_biosphere_from_openLCA)
df_biosphere_flows_from_openLCA.to_excel(output_path / "biosphere_flows_from_openLCA.xlsx")

# Free up memory
del ecoinvent_db_openlca


#%% Import ecoinvent data from ecoinvent XML setup
ecoinvent_db_xml: bw2io.importers.ecospold2.SingleOutputEcospold2Importer = import_XML_LCI_inventories(XML_LCI_filepath = LCI_ecoinvent_xml_datasets_folderpath_temp,
                                                                                                       db_name = ecoinvent_db_name_xml,
                                                                                                       biosphere_db_name = biosphere_db_name_xml,
                                                                                                       db_model_type_name = "cutoff",
                                                                                                       db_process_type_name = "unit",
                                                                                                       verbose = True)

print("\n-----------Linking statistics of current database import")
ecoinvent_db_xml.statistics()
print()

# Create the biosphere from XML file containing all elementary exchanges
biosphere_flows_from_xml_elementary_exchanges: list[dict] = create_XML_biosphere_from_elmentary_exchanges_file(filepath_ElementaryExchanges = LCIA_XML_elementary_exchanges_filepath_temp,
                                                                                                               biosphere_db_name = biosphere_db_name_xml)

# Create biosphere from XML LCI data
biosphere_flows_from_XML_LCI_data: list[dict] = create_XML_biosphere_from_LCI(db = ecoinvent_db_xml,
                                                                              biosphere_db_name = biosphere_db_name_xml)


# Read excel file containing the LCIA methods from ecoinvent
df_LCIA_methods_ecoinvent: pd.DataFrame = pd.read_excel(LCIA_XML_filepath, sheet_name = LCIA_XML_sheetname)

# Create a dict with biosphere flows that are not characterized in any of the ecoinvent LCIA methods
not_characterized_flows_xml: dict = elementary_flows_that_are_not_used_in_XML_methods(elementary_flows = biosphere_flows_from_XML_LCI_data, method_df = df_LCIA_methods_ecoinvent)

# Create a dict with bioshere flows that appear at least once in the ecoinvent database
flows_in_ecoinvent_xml: dict = {m["code"]: m for m in biosphere_flows_from_XML_LCI_data}

# Initialize variables
biosphere_from_XML: dict = {}
df_biosphere_from_XML: list[dict] = []

# Loop through each potential flow
for m in biosphere_flows_from_xml_elementary_exchanges + biosphere_flows_from_XML_LCI_data:
    
    ID: tuple[str, str] = (m["database"], m["code"])
    in_ecoinvent_database: bool = flows_in_ecoinvent_xml.get(m["code"]) is not None
    is_characterized: bool = not (not_characterized_flows_xml.get(ID) is not None)
    
    if ID not in biosphere_from_XML:
        biosphere_from_XML[ID] = m
        df_biosphere_from_XML += [{**m,
                                   "is_characterized_in_at_least_one_LCIA_method": is_characterized,
                                   "is_used_in_ecoinvent_database": in_ecoinvent_database}]

# Write biosphere from XML as dataframe
pd.DataFrame(df_biosphere_from_XML).to_excel(output_path / "biosphere_flows_from_XML.xlsx")

# Delete biosphere database from XML if already existing
if biosphere_db_name_xml in bw2data.databases:
    print("\n------- Delete database: " + biosphere_db_name_xml)
    del bw2data.databases[biosphere_db_name_xml]

# Register the XML biosphere database
print("\n-----------Write database: " + biosphere_db_name_xml)
bw2data.Database(biosphere_db_name_xml).write(biosphere_from_XML)

# Link biosphere flows to imported ecoinvent biosphere (from XML files)
ecoinvent_db_xml.apply_strategy(partial(link.link_biosphere_flows_externally,
                                        biosphere_db_name = biosphere_db_name_xml,
                                        biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                        other_biosphere_databases = None,
                                        linking_order = None,
                                        relink = False,
                                        strip = False,
                                        case_insensitive = False,
                                        remove_special_characters = False,
                                        verbose = True), verbose = True)

print("\n-----------Linking statistics of current database import")
ecoinvent_db_xml.statistics()
print()

# Delete database first, if existing
if ecoinvent_db_name_xml in bw2data.databases:
    print("\n-----------Delete database: " + ecoinvent_db_name_xml)
    del bw2data.databases[ecoinvent_db_name_xml]

print("\n-----------Write database: " + ecoinvent_db_name_xml)
ecoinvent_db_xml.write_database(overwrite = False)
print()

# Import ecoinvent LCIA methods from Excel file
xml_lcia_methods: list[dict] = import_XML_LCIA_methods(XML_LCIA_filepath = LCIA_XML_filepath_temp,
                                                       biosphere_db_name = biosphere_db_name_xml,
                                                       ecoinvent_version = None)

print("\n-----------Write methods from ecoinvent Excel")
register_XML_LCIA_methods(methods = xml_lcia_methods)

# Free up memory
del ecoinvent_db_xml, xml_lcia_methods



#%% Create JSON files containing biosphere flow data
ecoinvent_db_xml_migrated: bw2io.importers.ecospold2.SingleOutputEcospold2Importer = import_XML_LCI_inventories(XML_LCI_filepath = LCI_ecoinvent_xml_datasets_folderpath,
                                                                                                                db_name = ecoinvent_db_name_xml_migrated,
                                                                                                                biosphere_db_name = biosphere_db_name_simapro,
                                                                                                                db_model_type_name = "cutoff",
                                                                                                                db_process_type_name = "unit",
                                                                                                                verbose = True)


#%% Harmonize biospheres and create migration JSON

datasets_ecoinvent_simapro = {m["code"]: m for m in bw2data.Database(ecoinvent_db_name_simapro)}
datasets_ecoinvent_xml = {m["code"]: m for m in bw2data.Database(ecoinvent_db_name_xml)}

ecoinvent_xml_code_to_simapro_code_mapping: dict = {m["activity_code"] + "_" + m["reference_product_code"]: m["code"] for m in bw2data.Database(ecoinvent_db_name_simapro) if m["activity_code"] is not None and m["reference_product_code"] is not None}

reengineered_mapping: list[dict] = []

for code, ds in hp.progressbar(datasets_ecoinvent_xml.items()):
    
    code_simapro = ecoinvent_xml_code_to_simapro_code_mapping[code]
    ds_other = datasets_ecoinvent_simapro.get(code_simapro)
    
    if ds_other is None:
        continue
    
    FROM_act: dict = {"FROM_activity_database": ds_other["database"],
                      "FROM_activity_code": ds_other["code"],
                      }
    
    temp_mapping: dict = {}
    
    for m in ds_other.exchanges():
        
        if m["type"] != "biosphere":
            continue
        
        amount = m["amount"]
        
        if temp_mapping.get(amount) is not None:
            del temp_mapping[amount]
        
        else:
            temp_mapping[amount] = m.as_dict()
        
    
    for exc in ds.exchanges():
        
        if exc["type"] != "biosphere":
            continue
        
        amount = exc["amount"]
        matched = temp_mapping.get(amount)
        
        FROM_flow: dict = {"FROM_flow_database": exc["input"][0],
                           "FROM_flow_code": exc["input"][1],
                           "FROM_flow_name": exc["name"],
                           "FROM_flow_SimaPro_name": exc["SimaPro_name"],
                           "FROM_flow_categories": exc["categories"],
                           "FROM_flow_top_category": exc["top_category"],
                           "FROM_flow_sub_category": exc["sub_category"],
                           "FROM_flow_SimaPro_categories": exc["SimaPro_categories"],
                           "FROM_flow_location": exc["location"],
                           "FROM_flow_unit": exc["unit"],
                           "FROM_flow_SimaPro_unit": exc["SimaPro_unit"]}
        
        if matched is not None:
            
            TO_flow: dict = {"TO_flow_database": matched["input"][0],
                             "TO_flow_code": matched["input"][1],
                             "TO_flow_name": matched["name"],
                             "TO_flow_SimaPro_name": matched["SimaPro_name"],
                             "TO_flow_categories": matched["categories"],
                             "TO_flow_top_category": matched["top_category"],
                             "TO_flow_sub_category": matched["sub_category"],
                             "TO_flow_SimaPro_categories": matched["SimaPro_categories"],
                             "TO_flow_location": matched["location"],
                             "TO_flow_unit": matched["unit"],
                             "TO_flow_SimaPro_unit": matched["SimaPro_unit"]}
            
            multiplier: dict = {"multiplier": float(1)}
            
            reengineered_mapping += [{**FROM_act,
                                      **FROM_flow,
                                      **TO_flow,
                                      **multiplier}]
            
        else:
            reengineered_mapping += [{**FROM_act,
                                      **FROM_flow}]

pd.DataFrame(reengineered_mapping).to_csv(output_path / "reengineered_biosphere_mapping.csv")

# Import biosphere migration excel
df_biosphere_migration: pd.DataFrame = pd.read_excel(filepath_biosphere_migration_excel_data)
df_biosphere_migration.columns = [m.replace("_flow", "") for m in df_biosphere_migration.columns]
df_biosphere_migration["FROM_type"] = "biosphere"
df_biosphere_migration["TO_categories"] = df_biosphere_migration["TO_categories"].apply(ast.literal_eval)
df_biosphere_migration["TO_SimaPro_categories"] = df_biosphere_migration["TO_SimaPro_categories"].apply(ast.literal_eval)
cols_to_keep: list = [m for m in df_biosphere_migration.columns if ("TO_" in m or m in ["multiplier", "FROM_type", "FROM_code"]) and m not in ["TO_database"]]

# Create the structured migration dictionary from the excel file
biosphere_migration_data = create_structured_migration_dictionary_from_excel(df_biosphere_migration[cols_to_keep])

# Create the JSON object to be written
biosphere_migration_data_in_json_format = json.dumps(biosphere_migration_data, indent = 3)

# Write the biosphere dictionary to a JSON file
with open(filepath_biosphere_migration_json_data, "w") as outfile:
   outfile.write(biosphere_migration_data_in_json_format)

# Free up memory
del biosphere_migration_data, biosphere_migration_data_in_json_format


#%% Randonneur migration report
from collections import Counter

def migration_report(
    graph: list[dict],
    migrations: dict,
    fields: list[str],
    mapping: dict | None = None,
    edges_label: str = "exchanges",
    edge_filter=None,
    verbs: tuple[str, ...] = ("replace", "disaggregate"),
    case_sensitive: bool = False,
) -> dict:
    """Count which edges a randonneur migration will change. Run BEFORE migrate_edges."""
    rename = (mapping or {}).get("source", {})

    def norm(value):
        return value.lower() if isinstance(value, str) and not case_sensitive else value

    def key(obj: dict) -> tuple:
        return tuple(norm(obj.get(field)) for field in fields)

    sources = {}
    for verb in verbs:
        for entry in migrations.get(verb, []):
            source = {rename.get(k, k): v for k, v in entry["source"].items()}
            sources.setdefault(key(source), verb)

    matched_edges = Counter()
    matched_unique = {verb: set() for verb in verbs}
    for node in graph:
        for edge in node.get(edges_label, []):
            if edge_filter and not edge_filter(edge):
                continue
            verb = sources.get(key(edge))
            if verb:
                matched_edges[verb] += 1
                matched_unique[verb].add(key(edge))

    return {
        verb: {"edges": matched_edges[verb], "unique_exchanges": len(matched_unique[verb])}
        for verb in verbs
    }



#%% Migrate biosphere flows and register ecoinvent XML database

# # Apply biosphere migration
# ecoinvent_db_xml_migrated.apply_strategy(partial(migrate_from_json_file,
#                                                  json_migration_filepath = filepath_biosphere_migration_json_data,
#                                                  migrate_activities = False,
#                                                  migrate_exchanges = True),
#                                          verbose = True)

dp_bio, warnings_bio = build_datapackage_bio(
    input_path = filepath_biosphere_migration_excel_data,
    name = "rn_BIO",
    target_id = ecoinvent_db_name_xml_migrated,
    source_id = "ecoinvent-biosphere",
    contributors = None
)
write_outputs_bio(dp_bio, output_dir = output_path / "rn_BIO")

fp_bio_mapping_rn: pathlib.Path = output_path / "rn_BIO" / "rn_BIO.json"
rn_biosphere_migrations = json.loads(fp_bio_mapping_rn.read_text(encoding = "utf-8"))

for el in rn_biosphere_migrations["replace"]:
    source: dict = el["source"]
    target: dict = el["target"]
    
    for k1, v1 in source.items():
        if isinstance(v1, list):
            source[k1] = tuple(v1)
            
    for k2, v2 in target.items():
        if isinstance(v2, list):
            target[k2] = tuple(v2)
            
    
bio_migration_report = migration_report(
    ecoinvent_db_xml_migrated.data,
    rn_biosphere_migrations,
    fields = ["name", "categories", "unit", "location"],
    edge_filter=lambda exc: exc.get("type") == "biosphere"
)


ecoinvent_db_xml_migrated.data = rn.migrate_edges(
    graph = ecoinvent_db_xml_migrated.data,
    migrations = rn_biosphere_migrations,
    config = rn.MigrationConfig(
        fields = ["name", "categories", "unit", "location"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "biosphere",
        verbs = ["replace", "disaggregate"],
        verbose = True
    )
)


ecoinvent_db_xml_migrated.apply_strategy(partial(link.remove_linking,
                                                 production_exchanges = True,
                                                 substitution_exchanges = True,
                                                 technosphere_exchanges = True,
                                                 biosphere_exchanges = True), verbose = True)

ecoinvent_db_xml_migrated.apply_strategy(partial(link.link_activities_internally,
                                                 production_exchanges = True,
                                                 substitution_exchanges = True,
                                                 technosphere_exchanges = True,
                                                 relink = False,
                                                 strip = True,
                                                 case_insensitive = True,
                                                 remove_special_characters = False,
                                                 verbose = True), verbose = True)

# Apply external linking of biosphere flows
ecoinvent_db_xml_migrated.apply_strategy(partial(link.link_biosphere_flows_externally,
                                                 biosphere_db_name = biosphere_db_name_simapro,
                                                 biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                                 other_biosphere_databases = None,
                                                 linking_order = None,
                                                 relink = False,
                                                 strip = True,
                                                 case_insensitive = True,
                                                 remove_special_characters = False,
                                                 verbose = True), verbose = True)

# Write unlinked biosphere flows to XLSX
print("\n-----------Write unlinked flows to excel file")
ecoinvent_db_xml_migrated.write_excel(only_unlinked = True)
    
# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
ecoinvent_db_xml_migrated.statistics()
print()
 
# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = ecoinvent_db_xml_migrated,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)

# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
ecoinvent_db_xml_migrated.statistics()
print()

# Delete database first, if existing
if ecoinvent_db_name_xml_migrated in bw2data.databases:
    print("\n-----------Delete database: " + ecoinvent_db_name_xml_migrated)
    del bw2data.databases[ecoinvent_db_name_xml_migrated]

# Write database
print("\n-----------Write database: " + ecoinvent_db_name_xml_migrated)
ecoinvent_db_xml_migrated.write_database(overwrite = False)
print()

# Free up memory
del ecoinvent_db_xml_migrated


#%% Create correspondence mapping
correspondence_files_and_versions: list[tuple] = [
    ("Correspondence-File-v3.1-v3.2.xlsx", (3, 1), (3, 2)),
    ("Correspondence-File-v3.2-v3.3.xlsx", (3, 2), (3, 3)),
    ("Correspondence-File-v3.3-v3.4.xlsx", (3, 3), (3, 4)),
    ("Correspondence-File-v3.4-v3.5.xlsx", (3, 4), (3, 5)),
    ("Correspondence-File-v3.5-v3.6.xlsx", (3, 5), (3, 6)),
    ("Correspondence-File-v3.6-v3.7.1.xlsx", (3, 6), (3, 7, 1)),
    ("Correspondence-File-v3.7.1-v3.8.xlsx", (3, 7, 1), (3, 8)),
    ("Correspondence-File-v3.8-v3.9.1.xlsx", (3, 8), (3, 9, 1)),
    ("Correspondence-File-v3.8-v3.9.xlsx", (3, 8), (3, 9)),
    ("Correspondence-File-v3.9.1-v3.10.xlsx", (3, 9, 1), (3, 10)),
    ("Correspondence-File-v3.10.1-v3.11.xlsx", (3, 10, 1), (3, 11)),
    ("Correspondence-File-v3.10-v3.10.1.xlsx", (3, 10), (3, 10, 1)),
    ("Correspondence-File-v3.11-v3.12.xlsx", (3, 11), (3, 12)),
]

# Create correspondence object
correspondence_obj: Correspondence = Correspondence(ecoinvent_model_type = "cutoff")

# Add the correspondence data to the correspondence object
for filename, FROM_version, TO_version in correspondence_files_and_versions:
    correspondence_obj.read_correspondence_dataframe(filepath_correspondence_excel = here.parent.parent / "correspondence" / "data" / filename,
                                                     FROM_version = FROM_version,
                                                     TO_version = TO_version
                                                     )
    
# Get the standardized correspondence data and write to xlsx
correspondence_standardized_df: pd.DataFrame = correspondence_obj.standardized_df
correspondence_standardized_df.to_excel(output_path / "correspondence_files_standardized.xlsx", index = False)

#%% Specify the activities that can be mapped to
activities_to_migrate_to: list[dict] = [m.as_dict() for m in bw2data.Database(ecoinvent_db_name_xml_migrated)]
# activities_to_migrate_to: list[dict] = [m.as_dict() for m in bw2data.Database(ecoinvent_db_name_xml)]

# Initialize the activity harmonization class
ah: ActivityHarmonization = ActivityHarmonization()

# Add the items to which should be migrated to
for ds in activities_to_migrate_to:
    source: ActivityDefinition = ActivityDefinition(activity_code = ds.get("activity_code"), 
                                                    reference_product_code = ds.get("reference_product_code"),
                                                    activity_name = ds.get("activity_name"),
                                                    reference_product_name = ds.get("reference_product_name"),
                                                    name = ds.get("name"),
                                                    simapro_name = ds.get("SimaPro_name"),
                                                    location = ds.get("location"),
                                                    unit = ds.get("unit")
                                                    )
 
    # ah.add_TO(source = copy.deepcopy(source), target = copy.deepcopy(ds), multiplier = 1)
    ah.add_TO(source = source, target = copy.deepcopy(ds), multiplier = 1)

# Specify the fields to which should be mapped to
TO_fields = ("code",
             "name",
             "SimaPro_name",
             "categories",
             "top_category",
             "sub_category",
             "SimaPro_categories",
             "unit",
             "SimaPro_unit",
             "location")

#%% Trigger the encoding of the SBERT model from the TO's by calling the '.SBERT_mapping'
# This is a heavy calculation and will be done here once so that it can be reused
ah.SBERT_mapping

#%% Create default variables to log data
unsuccessfully_migrated: list[dict] = []
successfully_migrated: list[dict] = []

#%% Custom functions to facilitate repetitive tasks
def add_correspondence_mappings(activity_harmonization_obj: ActivityHarmonization,
                                correspondence_obj: Correspondence,
                                FROM_version: tuple[int, int],
                                TO_version: tuple[int, int]) -> None:
    
    # Create tuple of from and to version
    correspondence_from_to_version: tuple[tuple[int, int], tuple[int, int]] = (FROM_version, TO_version)

    # Interlink correspondence files
    correspondence_obj.interlink_correspondence_files(FROM_version, TO_version)
    interlinked_df: pd.DataFrame = correspondence_obj.df_interlinked_data[correspondence_from_to_version]
    
    # Add correspondence mappings to activity harmonization class
    for idx, row in interlinked_df.iterrows():
        
        # Create source activity definition
        source: ActivityDefinition = ActivityDefinition(activity_code = row["FROM_activity_uuid"],
                                                        reference_product_code = row["FROM_reference_product_uuid"],
                                                        activity_name = row["FROM_activity_name"],
                                                        reference_product_name = row["FROM_reference_product_name"],
                                                        name = None,
                                                        simapro_name = None,
                                                        location = row["FROM_location"],
                                                        unit = row["FROM_unit"]
                                                        )
        # Create target activity definition
        target: ActivityDefinition = ActivityDefinition(activity_code = row["TO_activity_uuid"],
                                                        reference_product_code = row["TO_reference_product_uuid"],
                                                        activity_name = row["TO_activity_name"],
                                                        reference_product_name = row["TO_reference_product_name"],
                                                        name = None,
                                                        simapro_name = None,
                                                        location = row["TO_location"],
                                                        unit = row["TO_unit"]
                                                        )
        # Add to harmonization object
        activity_harmonization_obj.add_to_correspondence_mapping(source = source,
                                                                 target = target,
                                                                 multiplier = row.get("Multiplier")
                                                                 )


def add_custom_mappings(activity_harmonization_obj: ActivityHarmonization,
                        custom_mapping_df: pd.DataFrame) -> None:
    
    # Add custom mappings to activity harmonization class
    for idx, row in custom_mapping_df.replace({float("NaN"): None}).iterrows():
        
        # Create source activity definition
        source: ActivityDefinition = ActivityDefinition(activity_code = None,
                                                        reference_product_code = None,
                                                        activity_name = None,
                                                        reference_product_name = None,
                                                        name = row["FROM_name"],
                                                        simapro_name = None,
                                                        location = row["FROM_location"],
                                                        unit = row["FROM_unit"]
                                                        )
        
        # Create target activity definition
        target: ActivityDefinition = ActivityDefinition(activity_code = None,
                                                        reference_product_code = None,
                                                        activity_name = row.get("TO_activity_name"),
                                                        reference_product_name = row.get("TO_reference_product_name"),
                                                        name = row["TO_name"],
                                                        simapro_name = None,
                                                        location = row.get("TO_location"),
                                                        unit = row.get("TO_unit")
                                                        )
        # Add to harmonization object
        activity_harmonization_obj.add_to_custom_mapping(source = source,
                                                         target = target,
                                                         multiplier = row["multiplier"]
                                                         )


def map_activities(db_name: str,
                   exchanges_to_migrate: list[dict],
                   activity_harmonization_obj: ActivityHarmonization) -> (tuple, pd.DataFrame, pd.DataFrame):
    
    # Initialize tuples
    successful: tuple = ()
    unsuccessful: tuple = ()
    
    # Loop through each exchange that should be migrated
    for _, exc in exchanges_to_migrate.items():
        
        # Create a query as activity definition object
        query: ActivityDefinition = ActivityDefinition(activity_code = exc.get("activity_code"), 
                                                       reference_product_code = exc.get("reference_product_code"), 
                                                       activity_name = exc["activity_name"],
                                                       reference_product_name = exc["reference_product_name"],
                                                       name = exc["name"],
                                                       simapro_name = exc["SimaPro_name"],
                                                       location = exc["location"],
                                                       unit = exc["unit"]
                                                       )
        # Map directly
        direct: tuple = activity_harmonization_obj.map_directly(query = query)
        if direct != ():
            successful += ((direct[0][0], direct[0][1], "Direct mapping"),)
            continue
        
        # Map using custom mapping
        custom: tuple = activity_harmonization_obj.map_using_custom_mapping(query = query)
        if custom != ():
            successful += ((custom[0][0], custom[0][1], "Custom mapping"),)
            continue
        
        # Map using correspondence files
        correspondence: tuple = activity_harmonization_obj.map_using_correspondence_mapping(query = query)
        if correspondence != ():
            successful += ((correspondence[0][0], correspondence[0][1], "Correspondence mapping"),)
            continue
        
        # If we end here, we were unsuccessful. We add the query
        unsuccessful += (query,)
            
    # If there are unsuccessful queries, try using the SBERT model to find an equivalent
    if len(unsuccessful) > 0:
        sbert: tuple = activity_harmonization_obj.map_using_SBERT_mapping(queries = unsuccessful,
                                                                          n = 3,
                                                                          cutoff = 0.90)
        successful += tuple([m + ("SBERT mapping",) for m in sbert])
    
    # Print the amount of exchanges that were successfully migrated
    print("{} exchanges migrated".format(len(successful)))
    
    # Check if the FROM location matches with any of the TO locations
    # If that is the case, we remove all TOs but the one with the matching location and set multiplier to 1
    counter: int = 0
    for FROM, TOs, linking_method in successful:
        FROM_location: (str | None) = FROM.get("location")
        TOs_updated: list[tuple[dict, float]] = [(TO, float(1)) for TO, multiplier in TOs if TO.get("location") is not None and TO.get("location") == FROM_location]
        
        if len(TOs_updated) > 0 and len(TOs) > 1:
            TOs: list[tuple[dict, float]] = TOs_updated
            counter += 1
    
    # Print the amount of exchanges where the TOs were adapted since they matched with the FROM location
    print("{} exchanges were replaced with the same location".format(counter))
    
    # Initialize variables
    _successful: list = []
    successfully_migrated: list = []
    unsuccessfully_migrated: list = []
    
    # Loop through each successfully linked activity and bring to a format to write a dataframe
    for FROM, TOs, linking_method in successful:
        _successful += [FROM]
        FROM_dict: dict = {"FROM_" + k: v for k, v in FROM.items()}
        
        for TO, multiplier in TOs:
            TO_dict: dict = {"TO_" + m: TO[m] for m in TO_fields if m in TO}            
            successfully_migrated += [{"database": db_name, **FROM_dict, "multiplier": multiplier, **TO_dict, "linking_method": linking_method}]    
    
    # Loop through each unsuccessfully linked activity and bring to a format to write a dataframe
    for unsuccessful_query in unsuccessful:
        unsuccessful_data: dict = unsuccessful_query.data
        
        if unsuccessful_data not in _successful:
            unsuccessfully_migrated += [{"database": db_name, **{"FROM_" + k: v for k, v in unsuccessful_data.items()}}]

    return successful, successfully_migrated, unsuccessfully_migrated


def convert_to_JSON_migration_format(successful: tuple[dict, list, str]) -> dict:
    
    # Initialize variables
    fields: tuple[str] = ("name", "unit", "location")
    data: list = []
    
    # Loop through each successfully linked activity and bring to the valid migration format
    for FROM, TOs, linking_method in successful:
        FROM_tuple: tuple = tuple([FROM[m] for m in fields])
        
        TOs_prepared: list = []
        for TO, multiplier in TOs:
            TO_filtered: dict = {m: TO[m] for m in TO_fields if m in TO}            
            TOs_prepared += [(TO_filtered, multiplier)]
        
        for exc_type in ("technosphere", "substitution"):
            data += [((exc_type,) + FROM_tuple, TOs_prepared)]
        
    # Merge to a valid migration dictionary
    return {"fields": ("type",) + fields, "data": data}


#%% Create the Agribalyse background activity migration --> all ecoinvent v3.9.1 found in the background from Agribalyse should be updated to ecoinvent v3.12, if possible
agribalyse_db_updated_simapro: bw2io.importers.base_lci.LCIImporter = import_SimaPro_LCI_inventories(SimaPro_CSV_LCI_filepaths = [LCI_agribalyse_simapro_folderpath / "AGB.CSV"],
                                                                                                     db_name = agribalyse_db_name_updated_simapro,
                                                                                                     encoding = "latin-1",
                                                                                                     delimiter = "\t",
                                                                                                     verbose = True)
agribalyse_db_updated_simapro.apply_strategy(unregionalize_biosphere)

agribalyse_db_updated_simapro.apply_strategy(partial(link.link_biosphere_flows_externally,
                                                     biosphere_db_name = biosphere_db_name_simapro,
                                                     biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                                     other_biosphere_databases = None,
                                                     linking_order = None,
                                                     relink = False,
                                                     strip = True,
                                                     case_insensitive = True,
                                                     remove_special_characters = False,
                                                     verbose = True), verbose = True)

agribalyse_db_updated_simapro.apply_strategy(partial(migrate_from_excel_file,
                                                     excel_migration_filepath = LCI_agribalyse_simapro_folderpath / "custom_migration_AGB.xlsx",
                                                     migrate_activities = False,
                                                     migrate_exchanges = True),
                                             verbose = True)

agribalyse_db_updated_simapro.apply_strategy(partial(link.link_activities_internally,
                                                     production_exchanges = True,
                                                     substitution_exchanges = True,
                                                     technosphere_exchanges = True,
                                                     relink = False,
                                                     strip = True,
                                                     case_insensitive = True,
                                                     remove_special_characters = False,
                                                     verbose = True), verbose = True)

print("\n------- Statistics")
agribalyse_db_updated_simapro.statistics()

# Make a new biosphere database for the flows which are currently not linked
# Add unlinked biosphere flows with a custom function
utils.add_unlinked_flows_to_biosphere_database(db = agribalyse_db_updated_simapro,
                                               biosphere_db_name_unlinked = unlinked_biosphere_db_name,
                                               biosphere_db_name = biosphere_db_name_simapro,
                                               verbose = True)
print("\n------- Statistics")
agribalyse_db_updated_simapro.statistics()


# We first extract all the IDs of the exchanges
agribalyse_exchanges_to_migrate_to_ecoinvent_IDs: set[tuple] = {exc["input"] for ds in copy.deepcopy(list(agribalyse_db_updated_simapro)) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# If the inventory is actually one of the exchange that should be mapped, we can exclude the exchanges within that inventory
agribalyse_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(agribalyse_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False) and (ds["database"], ds["code"]) not in agribalyse_exchanges_to_migrate_to_ecoinvent_IDs}
# agribalyse_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(agribalyse_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# Load dataframe with custom migration
agribalyse_delete_ref_prod_uuids_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_agribalyse_custom_mapping_harmonization, sheet_name = "delete_reference_product_uuids")
agribalyse_delete_ref_prod_uuids: list[tuple[str, str, str]] = [(m["name"], m["location"], m["unit"]) for idx, m in agribalyse_delete_ref_prod_uuids_df.iterrows()]

# Some reference product uuids are incorrect. We remove them manually.
for _, exc in agribalyse_exchanges_to_migrate_to_ecoinvent.items():
    
    # Set the reference product uuid to None if it is found in the df
    if (exc["name"], exc["location"], exc["unit"]) in agribalyse_delete_ref_prod_uuids:
        exc["reference_product_code"] = None

# Initialize the activity harmonization class
agribalyse_ah: ActivityHarmonization = copy.deepcopy(ah)

# Specify the from and to version for the correspondence mapping to be applied to the agribalyse database
agribalyse_correspondence_from_versions: list[tuple[int, int]] = [(3, 9, 1), (3, 8), (3, 6), (3, 3)]
agribalyse_correspondence_to_version: tuple[int, int] = (3, 11)

# Loop through each correspondence version that should be used for mapping
for agribalyse_correspondence_from_version in agribalyse_correspondence_from_versions:
    
    # Add the correspondence mappings to the harmonization object
    add_correspondence_mappings(activity_harmonization_obj = agribalyse_ah,
                                correspondence_obj = correspondence_obj,
                                FROM_version = agribalyse_correspondence_from_version,
                                TO_version = agribalyse_correspondence_to_version)


# Load dataframe with custom migration
agribalyse_custom_migration_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_agribalyse_custom_mapping_harmonization)

# Add the custom mappings to the harmonization object
add_custom_mappings(activity_harmonization_obj = agribalyse_ah,
                    custom_mapping_df = agribalyse_custom_migration_df)

# Find updates
agribalyse_successful, agribalyse_successful_for_df, agribalyse_unsuccessful_for_df = map_activities(db_name = agribalyse_db_name_updated_simapro,
                                                                                                     exchanges_to_migrate = agribalyse_exchanges_to_migrate_to_ecoinvent,
                                                                                                     activity_harmonization_obj = agribalyse_ah)
successfully_migrated += agribalyse_successful_for_df
unsuccessfully_migrated += agribalyse_unsuccessful_for_df

# Bring to valid migration format
AGB_background_ei_migration: dict = convert_to_JSON_migration_format(successful = agribalyse_successful)

# Create the JSON object to be written
AGB_background_ei_migration_in_json_format = json.dumps(AGB_background_ei_migration, indent = 3)

# Write the activity dictionary to a JSON file
with open(filepath_AGB_background_ei_migration_data, "w") as outfile:
   outfile.write(AGB_background_ei_migration_in_json_format)

# Free up memory
del agribalyse_ah, agribalyse_exchanges_to_migrate_to_ecoinvent, AGB_background_ei_migration, AGB_background_ei_migration_in_json_format


#%% Update the ecoinvent background activities in the Agribalyse database from v3.9.1 to v3.12 and register database
agribalyse_db_updated_simapro.apply_strategy(partial(link.remove_linking,
                                                     production_exchanges = False,
                                                     substitution_exchanges = True,
                                                     technosphere_exchanges = True,
                                                     biosphere_exchanges = False), verbose = True)

fp_tech_mapping_AGB: pathlib.Path = output_path / "technosphere_mapping_AGB.xlsx"
# pd.DataFrame(agribalyse_successful).to_excel(fp_tech_mapping_AGB.parent / "technosphere_mapping_AGB_new.xlsx")

dp_agb, warnings_agb = build_datapackage_tech(
    input_path = fp_tech_mapping_AGB,
    name = "rn_AGB",
    target_id = ecoinvent_db_name_xml_migrated,
    source_id = "agribalyse-3.9.1-ecoinvent-copies",
    contributors = None
)
write_outputs_tech(dp_agb, output_path / "rn_AGB")

fp_tech_mapping_AGB_rn: pathlib.Path = output_path / "rn_AGB" / "rn_AGB.json"
rn_agribalyse_migrations = json.loads(fp_tech_mapping_AGB_rn.read_text(encoding = "utf-8"))

agb_migration_report = migration_report(
    agribalyse_db_updated_simapro.data,
    rn_agribalyse_migrations,
    fields = ["SimaPro_name", "unit"],
    edge_filter=lambda exc: exc.get("type") == "technosphere"
)

agribalyse_db_updated_simapro.data = rn.migrate_edges(
    graph = agribalyse_db_updated_simapro.data,
    migrations = rn_agribalyse_migrations,
    config = rn.MigrationConfig(
        fields = ["SimaPro_name", "unit"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "technosphere",
        verbs = ["replace", "disaggregate"],
        verbose = True,
    )
)


# # Apply activity migration
# agribalyse_db_updated_simapro.apply_strategy(partial(migrate_from_json_file,
#                                                      json_migration_filepath = filepath_AGB_background_ei_migration_data,
#                                                      migrate_activities = False,
#                                                      migrate_exchanges = True),
#                                              verbose = True)

# Link to ecoinvent externally
agribalyse_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                     link_to_databases = (ecoinvent_db_name_xml_migrated,),
                                                     link_production_exchanges = False,
                                                     link_substitution_exchanges = True,
                                                     link_technosphere_exchanges = True,
                                                     relink = False,
                                                     case_insensitive = True,
                                                     strip = True,
                                                     remove_special_characters = False,
                                                     verbose = True), verbose = True)

# Link remaining ones that were not updated
agribalyse_db_updated_simapro.apply_strategy(partial(link.link_activities_internally,
                                                     production_exchanges = False,
                                                     substitution_exchanges = True,
                                                     technosphere_exchanges = True,
                                                     relink = False,
                                                     strip = True,
                                                     case_insensitive = True,
                                                     remove_special_characters = False,
                                                     verbose = True), verbose = True)


# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
agribalyse_n_datasets, agribalyse_n_exchanges, agribalyse_n_unlinked = agribalyse_db_updated_simapro.statistics()
print()

# Write unlinked biosphere flows to XLSX, if existing
if agribalyse_n_unlinked > 0:
    print("\n-----------Write unlinked flows to excel file")
    agribalyse_db_updated_simapro.write_excel(only_unlinked = True)

# Delete database first, if existing
if agribalyse_db_name_updated_simapro in bw2data.databases:
    print("\n-----------Delete database: " + agribalyse_db_name_updated_simapro)
    del bw2data.databases[agribalyse_db_name_updated_simapro]

# Write database, but only if there are no unlinked flows
if agribalyse_n_unlinked == 0:
    print("\n-----------Write database: " + agribalyse_db_name_updated_simapro)
    agribalyse_db_updated_simapro.write_database(overwrite = False)
    print()

# Free up memory
del agribalyse_db_updated_simapro


#%% Create the WFDLB background activity migration --> all ecoinvent v3.5 found in the background from WFLDB should be updated to ecoinvent v3.12, if possible

# Make a copy of the WFLDB database as database object
wfldb_db_updated_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(wfldb_db_name_updated_simapro)
wfldb_db_updated_simapro_data: list[dict] = [{**ds.as_dict(), **{"exchanges": [exc.as_dict() for exc in ds.exchanges()]}} for ds in bw2data.Database(wfldb_db_name_simapro)]
wfldb_db_updated_simapro.data: list[dict] = copy.deepcopy(wfldb_db_updated_simapro_data)
# wfldb_db_updated_simapro.data: list[dict] = copy.deepcopy(list(bw2data.Database(wfldb_db_name_simapro).load().values()))

# Rename the database with the new name
wfldb_db_updated_simapro.apply_strategy(partial(change_database_name,
                                                new_db_name = wfldb_db_name_updated_simapro,
                                                ))

# We first extract all the IDs of the exchanges
wfldb_exchanges_to_migrate_to_ecoinvent_IDs: set[tuple] = {exc["input"] for ds in copy.deepcopy(list(wfldb_db_updated_simapro)) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# If the inventory is actually one of the exchange that should be mapped, we can exclude the exchanges within that inventory
wfldb_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(wfldb_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False) and (ds["database"], ds["code"]) not in wfldb_exchanges_to_migrate_to_ecoinvent_IDs}
# wfldb_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(wfldb_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# Load dataframe with custom migration
wfldb_delete_ref_prod_uuids_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_wfldb_custom_mapping_harmonization, sheet_name = "delete_reference_product_uuids")
wfldb_delete_ref_prod_uuids: list[tuple[str, str, str]] = [(m["name"], m["location"], m["unit"]) for idx, m in wfldb_delete_ref_prod_uuids_df.iterrows()]

# Some reference product uuids are incorrect. We remove them manually.
for _, exc in wfldb_exchanges_to_migrate_to_ecoinvent.items():
    
    # Set the reference product uuid to None if it is found in the df
    if (exc["name"], exc["location"], exc["unit"]) in wfldb_delete_ref_prod_uuids:
        exc["reference_product_code"] = None

# Initialize the activity harmonization class
wfldb_ah: ActivityHarmonization = copy.deepcopy(ah)

# Specify the from and to version for the correspondence mapping to be applied to the wfldb database
wfldb_correspondence_from_versions: list[tuple[int, int]] = [(3, 5), (3, 10, 1), (3, 8), (3, 6), (3, 4)]
wfldb_correspondence_to_version: tuple[int, int] = (3, 11)

# Loop through each correspondence version that should be used for mapping
for wfldb_correspondence_from_version in wfldb_correspondence_from_versions:
    
    # Add the correspondence mappings to the harmonization object
    add_correspondence_mappings(activity_harmonization_obj = wfldb_ah,
                                correspondence_obj = correspondence_obj,
                                FROM_version = wfldb_correspondence_from_version,
                                TO_version = wfldb_correspondence_to_version)


# Load dataframe with custom migration
wfldb_custom_migration_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_wfldb_custom_mapping_harmonization, sheet_name = "custom_migration")

# Add the custom mappings to the harmonization object
add_custom_mappings(activity_harmonization_obj = wfldb_ah,
                    custom_mapping_df = wfldb_custom_migration_df)

# Find updates
wfldb_successful, wfldb_successful_for_df, wfldb_unsuccessful_for_df = map_activities(db_name = wfldb_db_name_updated_simapro,
                                                                                      exchanges_to_migrate = wfldb_exchanges_to_migrate_to_ecoinvent,
                                                                                      activity_harmonization_obj = wfldb_ah)
successfully_migrated += wfldb_successful_for_df
unsuccessfully_migrated += wfldb_unsuccessful_for_df

# Bring to valid migration format
WFLDB_background_ei_migration: dict = convert_to_JSON_migration_format(successful = wfldb_successful)

# Create the JSON object to be written
WFLDB_background_ei_migration_in_json_format = json.dumps(WFLDB_background_ei_migration, indent = 3)

# Write the activity dictionary to a JSON file
with open(filepath_WFLDB_background_ei_migration_data, "w") as outfile:
   outfile.write(WFLDB_background_ei_migration_in_json_format)

# Free up memory
del wfldb_ah, wfldb_db_updated_simapro_data, wfldb_exchanges_to_migrate_to_ecoinvent, WFLDB_background_ei_migration, WFLDB_background_ei_migration_in_json_format


#%% Update the ecoinvent background activities in the World Food LCA database from v3.5 to v3.12 and register database
wfldb_db_updated_simapro.apply_strategy(partial(link.remove_linking,
                                                production_exchanges = False,
                                                substitution_exchanges = True,
                                                technosphere_exchanges = True,
                                                biosphere_exchanges = False), verbose = True)

fp_tech_mapping_WFLDB: pathlib.Path = output_path / "technosphere_mapping_WFLDB.xlsx"
# pd.DataFrame(wfldb_successful).to_excel(fp_tech_mapping_WFLDB.parent / "technosphere_mapping_WFLDB_new.xlsx")

dp_wfldb, warnings_wfldb = build_datapackage_tech(
    input_path = fp_tech_mapping_WFLDB,
    name = "rn_WFLDB",
    target_id = ecoinvent_db_name_xml_migrated,
    source_id = "worldfoodlca-3.5-ecoinvent-copies",
    contributors = None
)
write_outputs_tech(dp_wfldb, output_path / "rn_WFLDB")

fp_tech_mapping_WFLDB_rn: pathlib.Path = output_path / "rn_WFLDB" / "rn_WFLDB.json"
rn_wfldb_migrations = json.loads(fp_tech_mapping_WFLDB_rn.read_text(encoding = "utf-8"))

wfldb_migration_report = migration_report(
    wfldb_db_updated_simapro.data,
    rn_wfldb_migrations,
    fields = ["SimaPro_name", "unit"],
    edge_filter=lambda exc: exc.get("type") == "technosphere"
)

wfldb_db_updated_simapro.data = rn.migrate_edges(
    graph = wfldb_db_updated_simapro.data,
    migrations = rn_wfldb_migrations,
    config = rn.MigrationConfig(
        fields = ["SimaPro_name", "unit"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "technosphere",
        verbs = ["replace", "disaggregate"],
        verbose = True
    )
)


# # Apply activity migration
# wfldb_db_updated_simapro.apply_strategy(partial(migrate_from_json_file,
#                                                 json_migration_filepath = filepath_WFLDB_background_ei_migration_data,
#                                                 migrate_activities = False,
#                                                 migrate_exchanges = True),
#                                         verbose = True)

# Link to ecoinvent externally
wfldb_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                link_to_databases = (ecoinvent_db_name_xml_migrated,),
                                                link_production_exchanges = False,
                                                link_substitution_exchanges = True,
                                                link_technosphere_exchanges = True,
                                                relink = False,
                                                case_insensitive = True,
                                                strip = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

# Link remaining ones that were not updated
wfldb_db_updated_simapro.apply_strategy(partial(link.link_activities_internally,
                                                production_exchanges = False,
                                                substitution_exchanges = True,
                                                technosphere_exchanges = True,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

wfldb_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                link_to_databases = (ecoinvent_db_name_simapro_unreg,),
                                                link_production_exchanges = False,
                                                link_substitution_exchanges = True,
                                                link_technosphere_exchanges = True,
                                                relink = False,
                                                case_insensitive = True,
                                                strip = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
wfldb_n_datasets, wfldb_n_exchanges, wfldb_n_unlinked = wfldb_db_updated_simapro.statistics()
print()

# Write unlinked biosphere flows to XLSX, if existing
if wfldb_n_unlinked > 0:
    print("\n-----------Write unlinked flows to excel file")
    wfldb_db_updated_simapro.write_excel(only_unlinked = True)

# Delete database first, if existing
if wfldb_db_name_updated_simapro in bw2data.databases:
    print("\n-----------Delete database: " + wfldb_db_name_updated_simapro)
    del bw2data.databases[wfldb_db_name_updated_simapro]

# Write database, but only if there are no unlinked flows
if wfldb_n_unlinked == 0:
    print("\n-----------Write database: " + wfldb_db_name_updated_simapro)
    wfldb_db_updated_simapro.write_database(overwrite = False)
    print()

# Free up memory
del wfldb_db_updated_simapro



#%% Create the SALCA background activity migration --> all ecoinvent v3.11 found in the background from SALCA should be updated to ecoinvent v3.12 from XML, if possible

# Make a copy of the SALCA database as database object
salca_db_updated_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(salca_db_name_updated_simapro)
salca_db_updated_simapro_data: list[dict] = [{**ds.as_dict(), **{"exchanges": [exc.as_dict() for exc in ds.exchanges()]}} for ds in bw2data.Database(salca_db_name_simapro)]
salca_db_updated_simapro.data: list[dict] = copy.deepcopy(salca_db_updated_simapro_data)
# salca_db_updated_simapro.data: list[dict] = copy.deepcopy(list(bw2data.Database(salca_db_name_simapro).load().values()))

# Rename the database with the new name
salca_db_updated_simapro.apply_strategy(partial(change_database_name,
                                                new_db_name = salca_db_name_updated_simapro,
                                                ))

# We first extract all the IDs of the exchanges
salca_exchanges_to_migrate_to_ecoinvent_IDs: set[tuple] = {exc["input"] for ds in copy.deepcopy(list(salca_db_updated_simapro)) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# If the inventory is actually one of the exchange that should be mapped, we can exclude the exchanges within that inventory
salca_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(salca_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False) and (ds["database"], ds["code"]) not in salca_exchanges_to_migrate_to_ecoinvent_IDs}
# salca_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(salca_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# Load dataframe
salca_delete_ref_prod_uuids_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_salca_custom_mapping_harmonization, sheet_name = "delete_reference_product_uuids")
salca_delete_ref_prod_uuids: list[tuple[str, str, str]] = [(m["name"], m["location"], m["unit"]) for idx, m in salca_delete_ref_prod_uuids_df.iterrows()]

# Some reference product uuids are incorrect. We remove them manually.
for _, exc in salca_exchanges_to_migrate_to_ecoinvent.items():
    
    # Set the reference product uuid to None if it is found in the df
    if (exc["name"], exc["location"], exc["unit"]) in salca_delete_ref_prod_uuids:
        exc["reference_product_code"] = None

# Initialize the activity harmonization class
salca_ah: ActivityHarmonization = copy.deepcopy(ah)

# Specify the from and to version for the correspondence mapping to be applied to the salca database
salca_correspondence_from_versions: list[tuple[int, int]] = [(3, 10), (3, 9, 1), (3, 8), (3, 6), (3, 5)]
salca_correspondence_to_version: tuple[int, int] = (3, 11)

# Loop through each correspondence version that should be used for mapping
for salca_correspondence_from_version in salca_correspondence_from_versions:
    
    # Add the correspondence mappings to the harmonization object
    add_correspondence_mappings(activity_harmonization_obj = salca_ah,
                                correspondence_obj = correspondence_obj,
                                FROM_version = salca_correspondence_from_version,
                                TO_version = salca_correspondence_to_version)

# Load dataframe with custom migration
salca_custom_migration_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_salca_custom_mapping_harmonization)

# Add the custom mappings to the harmonization object
add_custom_mappings(activity_harmonization_obj = salca_ah,
                    custom_mapping_df = salca_custom_migration_df)

# Find updates
salca_successful, salca_successful_for_df, salca_unsuccessful_for_df = map_activities(db_name = salca_db_name_updated_simapro,
                                                                                      exchanges_to_migrate = salca_exchanges_to_migrate_to_ecoinvent,
                                                                                      activity_harmonization_obj = salca_ah)
successfully_migrated += salca_successful_for_df
unsuccessfully_migrated += salca_unsuccessful_for_df

# Bring to valid migration format
SALCA_background_ei_migration: dict = convert_to_JSON_migration_format(successful = salca_successful)

# Create the JSON object to be written
SALCA_background_ei_migration_in_json_format = json.dumps(SALCA_background_ei_migration, indent = 3)

# Write the activity dictionary to a JSON file
with open(filepath_SALCA_background_ei_migration_data, "w") as outfile:
   outfile.write(SALCA_background_ei_migration_in_json_format)

# Free up memory
del salca_ah, salca_db_updated_simapro_data, salca_exchanges_to_migrate_to_ecoinvent, SALCA_background_ei_migration, SALCA_background_ei_migration_in_json_format

#%% Update the ecoinvent background activities in the SALCA database from v3.11 to v3.12 (XML) and register database
salca_db_updated_simapro.apply_strategy(partial(link.remove_linking,
                                                production_exchanges = False,
                                                substitution_exchanges = True,
                                                technosphere_exchanges = True,
                                                biosphere_exchanges = False), verbose = True)

fp_tech_mapping_SALCA: pathlib.Path = output_path / "technosphere_mapping_SALCA.xlsx"
# pd.DataFrame(salca_successful).to_excel(fp_tech_mapping_SALCA.parent / "technosphere_mapping_SALCA_new.xlsx")

dp_salca, warnings_salca = build_datapackage_tech(
    input_path = fp_tech_mapping_SALCA,
    name = "rn_SALCA",
    target_id = ecoinvent_db_name_xml_migrated,
    source_id = "salca-3.11-ecoinvent-copies",
    contributors = None
)
write_outputs_tech(dp_salca, output_path / "rn_SALCA")

fp_tech_mapping_SALCA_rn: pathlib.Path = output_path / "rn_SALCA" / "rn_SALCA.json"
rn_salca_migrations = json.loads(fp_tech_mapping_SALCA_rn.read_text(encoding = "utf-8"))

salca_migration_report = migration_report(
    salca_db_updated_simapro.data,
    rn_salca_migrations,
    fields = ["SimaPro_name", "unit"],
    edge_filter=lambda exc: exc.get("type") == "technosphere"
)

salca_db_updated_simapro.data = rn.migrate_edges(
    graph = salca_db_updated_simapro.data,
    migrations = rn_salca_migrations,
    config = rn.MigrationConfig(
        fields = ["SimaPro_name", "unit"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "technosphere",
        verbs = ["replace", "disaggregate"],
        verbose = True
    )
)

# # Apply activity migration
# salca_db_updated_simapro.apply_strategy(partial(migrate_from_json_file,
#                                                 json_migration_filepath = filepath_SALCA_background_ei_migration_data,
#                                                 migrate_activities = False,
#                                                 migrate_exchanges = True),
#                                         verbose = True)

# Link to ecoinvent and wfldb externally
salca_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                link_to_databases = (ecoinvent_db_name_xml_migrated,),
                                                link_production_exchanges = False,
                                                link_substitution_exchanges = True,
                                                link_technosphere_exchanges = True,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

# Link remaining ones that were not updated
salca_db_updated_simapro.apply_strategy(partial(link.link_activities_internally,
                                                production_exchanges = False,
                                                substitution_exchanges = True,
                                                technosphere_exchanges = True,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

salca_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                link_to_databases = (ecoinvent_db_name_simapro_unreg,),
                                                link_production_exchanges = False,
                                                link_substitution_exchanges = True,
                                                link_technosphere_exchanges = True,
                                                relink = False,
                                                case_insensitive = True,
                                                strip = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

salca_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                link_to_databases = (wfldb_db_name_updated_simapro,),
                                                link_production_exchanges = False,
                                                link_substitution_exchanges = True,
                                                link_technosphere_exchanges = True,
                                                relink = False,
                                                strip = True,
                                                case_insensitive = True,
                                                remove_special_characters = False,
                                                verbose = True), verbose = True)

# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
salca_n_datasets, salca_n_exchanges, salca_n_unlinked = salca_db_updated_simapro.statistics()
print()

# Write unlinked biosphere flows to XLSX, if existing
if salca_n_unlinked > 0:
    print("\n-----------Write unlinked flows to excel file")
    salca_db_updated_simapro.write_excel(only_unlinked = True)

# Delete database first, if existing
if salca_db_name_updated_simapro in bw2data.databases:
    print("\n-----------Delete database: " + salca_db_name_updated_simapro)
    del bw2data.databases[salca_db_name_updated_simapro]
    
# Write database
print("\n-----------Write database: " + salca_db_name_updated_simapro)
salca_db_updated_simapro.write_database(overwrite = False)
print()

# Free up memory
del salca_db_updated_simapro


#%% Create the Agrifootprint activity migration --> all ecoinvent v3.10.1 found in the background from AgriFootprint should be updated to ecoinvent v3.12, if possible

# Make a copy of the Agrifootprint database as database object
agrifootprint_db_updated_simapro: bw2io.importers.base_lci.LCIImporter = bw2io.importers.base_lci.LCIImporter(agrifootprint_db_name_updated_simapro)
agrifootprint_db_updated_simapro_data: list[dict] = [{**ds.as_dict(), **{"exchanges": [exc.as_dict() for exc in ds.exchanges()]}} for ds in bw2data.Database(agrifootprint_db_name_simapro)]
agrifootprint_db_updated_simapro.data: list[dict] = copy.deepcopy(agrifootprint_db_updated_simapro_data)
# agrifootprint_db_updated_simapro.data: list[dict] = copy.deepcopy(list(bw2data.Database(agrifootprint_db_name_simapro).load().values()))

# Rename the database with the new name
agrifootprint_db_updated_simapro.apply_strategy(partial(change_database_name,
                                                        new_db_name = agrifootprint_db_name_updated_simapro,
                                                        ))

# We first extract all the IDs of the exchanges
agrifootprint_exchanges_to_migrate_to_ecoinvent_IDs: set[tuple] = {exc["input"] for ds in copy.deepcopy(list(agrifootprint_db_updated_simapro)) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# If the inventory is actually one of the exchange that should be mapped, we can exclude the exchanges within that inventory
agrifootprint_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(agrifootprint_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False) and (ds["database"], ds["code"]) not in agrifootprint_exchanges_to_migrate_to_ecoinvent_IDs}
# agrifootprint_exchanges_to_migrate_to_ecoinvent: dict = {(exc["name"], exc["unit"], exc["location"]): exc for ds in list(agrifootprint_db_updated_simapro) for exc in ds["exchanges"] if exc["type"] not in ["production", "biosphere"] and exc.get("is_ecoinvent", False)}

# Initialize the activity harmonization class
agrifootprint_ah: ActivityHarmonization = copy.deepcopy(ah)

# Specify the from and to version for the correspondence mapping to be applied to the agrifootprint database
agrifootprint_correspondence_from_versions: list[tuple[int, int]] = [(3, 10, 1)]
agrifootprint_correspondence_to_version: tuple[int, int] = (3, 11)

# Loop through each correspondence version that should be used for mapping
for agrifootprint_correspondence_from_version in agrifootprint_correspondence_from_versions:
    
    # Add the correspondence mappings to the harmonization object
    add_correspondence_mappings(activity_harmonization_obj = agrifootprint_ah,
                                correspondence_obj = correspondence_obj,
                                FROM_version = agrifootprint_correspondence_from_version,
                                TO_version = agrifootprint_correspondence_to_version)

# Load dataframe with custom migration
agrifootprint_custom_migration_df: pd.DataFrame = pd.read_excel(LCI_ecoinvent_xml_folderpath / filename_agrifootprint_custom_mapping_harmonization)

# Add the custom mappings to the harmonization object
add_custom_mappings(activity_harmonization_obj = agrifootprint_ah,
                    custom_mapping_df = agrifootprint_custom_migration_df)

# Find updates
agrifootprint_successful, agrifootprint_successful_for_df, agrifootprint_unsuccessful_for_df = map_activities(db_name = agrifootprint_db_name_updated_simapro,
                                                                                                              exchanges_to_migrate = agrifootprint_exchanges_to_migrate_to_ecoinvent,
                                                                                                              activity_harmonization_obj = agrifootprint_ah)
successfully_migrated += agrifootprint_successful_for_df
unsuccessfully_migrated += agrifootprint_unsuccessful_for_df

# Bring to valid migration format
AGF_background_ei_migration: dict = convert_to_JSON_migration_format(successful = agrifootprint_successful)

# Create the JSON object to be written
AGF_background_ei_migration_in_json_format = json.dumps(AGF_background_ei_migration, indent = 3)

# Write the activity dictionary to a JSON file
with open(filepath_AGF_background_ei_migration_data, "w") as outfile:
   outfile.write(AGF_background_ei_migration_in_json_format)

# Free up memory
del agrifootprint_ah, agrifootprint_db_updated_simapro_data, agrifootprint_exchanges_to_migrate_to_ecoinvent, AGF_background_ei_migration, AGF_background_ei_migration_in_json_format


#%% Update the ecoinvent background activities in the AgriFootprint database from v3.8 to v3.12 and register database
agrifootprint_db_updated_simapro.apply_strategy(partial(link.remove_linking,
                                                        production_exchanges = False,
                                                        substitution_exchanges = True,
                                                        technosphere_exchanges = True,
                                                        biosphere_exchanges = False), verbose = True)

fp_tech_mapping_AGF: pathlib.Path = output_path / "technosphere_mapping_AGF.xlsx"
# pd.DataFrame(agrifootprint_successful).to_excel(fp_tech_mapping_AGF.parent / "technosphere_mapping_AGF_new.xlsx")

dp_agf, warnings_agf = build_datapackage_tech(
    input_path = fp_tech_mapping_AGF,
    name = "rn_AGF",
    target_id = ecoinvent_db_name_xml_migrated,
    source_id = "agrifootprint-3.10.1-ecoinvent-copies",
    contributors = None
)
write_outputs_tech(dp_agf, output_path / "rn_AGF")

fp_tech_mapping_AGF_rn: pathlib.Path = output_path / "rn_AGF" / "rn_AGF.json"
rn_agf_migrations = json.loads(fp_tech_mapping_AGF_rn.read_text(encoding = "utf-8"))

agf_migration_report = migration_report(
    agrifootprint_db_updated_simapro.data,
    rn_agf_migrations,
    fields = ["SimaPro_name", "unit"],
    edge_filter=lambda exc: exc.get("type") == "technosphere"
)

agrifootprint_db_updated_simapro.data = rn.migrate_edges(
    graph = agrifootprint_db_updated_simapro.data,
    migrations = rn_agf_migrations,
    config = rn.MigrationConfig(
        fields = ["SimaPro_name", "unit"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "technosphere",
        verbs = ["replace", "disaggregate"],
        verbose = True
    )
)

agrifootprint_db_updated_simapro.data = rn.migrate_edges(
    graph = agrifootprint_db_updated_simapro.data,
    migrations = rn_agf_migrations,
    config = rn.MigrationConfig(
        fields = ["SimaPro_name", "unit"],
        edges_label = "exchanges",
        edge_filter = lambda exc: exc.get("type") == "substitution",
        verbs = ["replace", "disaggregate"],
        verbose = True
    )
)

# # Apply activity migration
# agrifootprint_db_updated_simapro.apply_strategy(partial(migrate_from_json_file,
#                                                         json_migration_filepath = filepath_AGF_background_ei_migration_data,
#                                                         migrate_activities = False,
#                                                         migrate_exchanges = True),
#                                         verbose = True)

# Link to ecoinvent externally
agrifootprint_db_updated_simapro.apply_strategy(partial(link.link_activities_externally,
                                                        link_to_databases = (ecoinvent_db_name_xml_migrated,),
                                                        link_production_exchanges = False,
                                                        link_substitution_exchanges = True,
                                                        link_technosphere_exchanges = True,
                                                        relink = False,
                                                        case_insensitive = True,
                                                        strip = True,
                                                        remove_special_characters = False,
                                                        verbose = True), verbose = True)

# Link remaining ones that were not updated
agrifootprint_db_updated_simapro.apply_strategy(partial(link.link_activities_internally,
                                                        production_exchanges = False,
                                                        substitution_exchanges = True,
                                                        technosphere_exchanges = True,
                                                        relink = False,
                                                        strip = True,
                                                        case_insensitive = True,
                                                        remove_special_characters = False,
                                                        verbose = True), verbose = True)


# Show statistic of current linking of database import
print("\n-----------Linking statistics of current database import")
agrifootprint_n_datasets, agrifootprint_n_exchanges, agrifootprint_n_unlinked = agrifootprint_db_updated_simapro.statistics()
print()

# Write unlinked biosphere flows to XLSX, if existing
if agrifootprint_n_unlinked > 0:
    print("\n-----------Write unlinked flows to excel file")
    agrifootprint_db_updated_simapro.write_excel(only_unlinked = True)

# Delete database first, if existing
if agrifootprint_db_name_updated_simapro in bw2data.databases:
    print("\n-----------Delete database: " + agrifootprint_db_name_updated_simapro)
    del bw2data.databases[agrifootprint_db_name_updated_simapro]

# Write database
print("\n-----------Write database: " + agrifootprint_db_name_updated_simapro)
agrifootprint_db_updated_simapro.write_database(overwrite = False)
print()

# Free up memory
del agrifootprint_db_updated_simapro


#%% Create migration tables
pd.DataFrame(successfully_migrated).to_excel(output_path / "background_ei_flows_successfully_migrated.xlsx")
pd.DataFrame(unsuccessfully_migrated).to_excel(output_path / "background_ei_flows_unsuccessfully_migrated.xlsx")

#%% Run LCA calculation

# Methods to use for the LCA calculation
simapro_EF_LCIA_name: str = "Environmental Footprint v3.1"
ecoinvent_EF_LCIA_name: str = "EF v3.1"
openlca_EF_LCIA_name: str = "EF v3.1 (openLCA)"
simapro_methods: list[tuple[str]] = [m for m in bw2data.methods if m[0] == simapro_EF_LCIA_name]
ecoinvent_methods: list[tuple[str]] = [m for m in bw2data.methods if m[0] == ecoinvent_EF_LCIA_name]
openlca_methods: list[tuple[str]] = [m for m in bw2data.methods if m[0] == openlca_EF_LCIA_name]
methods_all: list[tuple] = list(bw2data.methods)

# Check if all specified methods are registered in the Brightway background
for method in simapro_methods + ecoinvent_methods + openlca_methods:
    error: bool = False
    if method not in bw2data.methods:
        error: bool = True
        print("Method not registered: '{}'".format(method))

# If unregistered methods have been detected, raise error
if error:
    raise ValueError("Unregistered methods detected.")


#%% Calculation 1

filename_to_db_name_and_methods_mapping: dict[str, str] = {
    "LCA_results_ecoinvent_simapro": (ecoinvent_db_name_simapro, simapro_methods),
    "LCA_results_ecoinvent_simapro_unreg": (ecoinvent_db_name_simapro_unreg, simapro_methods),
    "LCA_results_ecoinvent_xml": (ecoinvent_db_name_xml, ecoinvent_methods),
    "LCA_results_ecoinvent_openlca": (ecoinvent_db_name_openlca, openlca_methods),
    "LCA_results_ecoinvent_xml_migrated": (ecoinvent_db_name_xml_migrated, simapro_methods)
}

dfs_impacts: dict[str, list[dict]] = {}

for filename, (db_name, methods) in filename_to_db_name_and_methods_mapping.items():
    print(filename)
    
    df_impacts: pd.DataFrame = calculate_all_impacts(
        db_name,
        methods = methods,
        activity_fields = {
            "Activity_name": "name",
            "Activity_SimaPro_name": "SimaPro name",
            "Activity_categories": "categories",
            "Activity_unit": "unit",
            "Activity_location": "location"
        }
    )

    df_impacts.to_excel(output_path / (filename + ".xlsx"))
    dfs_impacts[filename] = df_impacts.to_dict("records")


df_cfs_simapro: pd.DataFrame = extract_characterization_factors(methods = simapro_methods)
df_cfs_xml: pd.DataFrame = extract_characterization_factors(methods = ecoinvent_methods)
df_cfs_openlca: pd.DataFrame = extract_characterization_factors(methods = openlca_methods)

df_cfs_simapro.to_excel(output_path / "cfs_simapro.xlsx")
df_cfs_xml.to_excel(output_path / "cfs_xml.xlsx")
df_cfs_openlca.to_excel(output_path / "cfs_openlca.xlsx")

del df_impacts, df_cfs_simapro, df_cfs_xml, df_cfs_openlca

#%% Comparison 1

# Extract all inventories
# ... from ecoinvent (SimaPro)
ecoinvent_simapro_inventories: list = [m for m in bw2data.Database(ecoinvent_db_name_simapro)]

# ... from ecoinvent (SimaPro), but unregionalized
ecoinvent_simapro_inventories_unreg: list = [m for m in bw2data.Database(ecoinvent_db_name_simapro_unreg)]

# ... from ecoinvent (XML)
ecoinvent_xml_inventories: list = [m for m in bw2data.Database(ecoinvent_db_name_xml)]

# ... from ecoinvent (openLCA)
ecoinvent_openlca_inventories: list = [m for m in bw2data.Database(ecoinvent_db_name_openlca)]


ecoinvent_xml_code_to_simapro_code_mapping: dict = {
    m["activity_code"] + "_" + m["reference_product_code"]: m["code"]
    for m in ecoinvent_simapro_inventories
    if m["activity_code"] is not None and m["reference_product_code"] is not None
}

pattern1: str = "^# DescriptionecoQuery: (https://.*)/documentationecoQuery(.*)$"
pattern2: str = "^# DescriptionecoQuery: (https://.*)/documentation(.*)$"
df_ecoinvent_database_overview: pd.DataFrame = pd.read_excel(here / "Database-Overview-for-ecoinvent-v3.11.xlsx", sheet_name = "Cut-Off AO")
ecoquery_doc_to_xml_code_mapping: dict = {row["ecoQuery URL"]: row["Activity UUID & Product UUID"] for idx, row in df_ecoinvent_database_overview.iterrows()}

openlca_code_to_xml_code_mapping: dict = {}
for item in ecoinvent_openlca_inventories:
    
    try:
        ecoquery_doc: str = re.match(pattern1, item["simapro metadata"]["Comment"])[1] + "/documentation"
    except:
        ecoquery_doc: str = re.match(pattern2, item["simapro metadata"]["Comment"])[1] + "/documentation"

    xml_code: str = ecoquery_doc_to_xml_code_mapping[ecoquery_doc]
    openlca_code_to_xml_code_mapping[item["code"]] = xml_code



for m in dfs_impacts["LCA_results_ecoinvent_xml"]:
    m["Activity_code"] = ecoinvent_xml_code_to_simapro_code_mapping[m["Activity_code"]]


for m in dfs_impacts["LCA_results_ecoinvent_openlca"]:
    xml_code: str = openlca_code_to_xml_code_mapping[m["Activity_code"]]
    m["Activity_code"] = ecoinvent_xml_code_to_simapro_code_mapping[xml_code]
    

df_1: pd.DataFrame = pd.DataFrame(
    dfs_impacts["LCA_results_ecoinvent_simapro"] + 
    dfs_impacts["LCA_results_ecoinvent_xml"] + 
    dfs_impacts["LCA_results_ecoinvent_openlca"]
)
df_1.to_csv(output_path / "comparison_ecoinvent_SimaPro_XML_openLCA.csv")


df_LCIA_mapping: pd.DataFrame = pd.read_excel(here / "LCIA_method_mapping.xlsx")

LCIA_mapping: dict = {}

for idx, line in df_LCIA_mapping.iterrows():
    LCIA_mapping[literal_eval(line["SimaPro"])] = line["Standardized_name"]
    LCIA_mapping[literal_eval(line["XML"])] = line["Standardized_name"]
    LCIA_mapping[literal_eval(line["OpenLCA"])] = line["Standardized_name"]

df_1["Method_standardized"] = [LCIA_mapping.get(m, "") for m in list(df_1["Method"])]
df_1.query("Method_standardized != ''").to_csv(output_path / "comparison_ecoinvent_SimaPro_XML_openLCA_filtered.csv")

del df_1


#%% Comparison 2

# Extract all inventories
# ... from migrated ecoinvent (XML)
ecoinvent_xml_inventories_migrated: list = [m for m in bw2data.Database(ecoinvent_db_name_xml_migrated)]

# ... from Agribalyse (SimaPro) with ecoinvent v3.8 background
agribalyse_simapro_inventories: list = [m for m in bw2data.Database(agribalyse_db_name_simapro)]

# ... from Agribalyse (SimaPro) with ecoinvent v3.10 background
agribalyse_updated_simapro_inventories: list = [m for m in bw2data.Database(agribalyse_db_name_updated_simapro)]

# ... from WFLDB (SimaPro) with ecoinvent v3.5 background
wfldb_simapro_inventories: list = [m for m in bw2data.Database(wfldb_db_name_simapro)]

# ... from WFLDB (SimaPro) with ecoinvent v3.10 background
wfldb_updated_simapro_inventories: list = [m for m in bw2data.Database(wfldb_db_name_updated_simapro)]

# ... from SALCA (SimaPro) with ecoinvent v3.10 background
salca_simapro_inventories: list = [m for m in bw2data.Database(salca_db_name_simapro)]

# ... from SALCA (SimaPro) with ecoinvent v3.10 background
salca_updated_simapro_inventories: list = [m for m in bw2data.Database(salca_db_name_updated_simapro)]

# ... from AgriFootprint (SimaPro) with ecoinvent v3.8 background
agrifootprint_simapro_inventories: list = [m for m in bw2data.Database(agrifootprint_db_name_simapro)]

# ... from AgriFootprint (SimaPro) with ecoinvent v3.10 background
agrifootprint_updated_simapro_inventories: list = [m for m in bw2data.Database(agrifootprint_db_name_updated_simapro)]


db_name_foods: list[str] = [
    agribalyse_db_name_simapro,
    agribalyse_db_name_updated_simapro,
    wfldb_db_name_simapro,
    wfldb_db_name_updated_simapro,
    salca_db_name_simapro,
    salca_db_name_updated_simapro,
    agrifootprint_db_name_simapro,
    agrifootprint_db_name_updated_simapro
]


impacts_foods: list[dict] = []

for db_name in db_name_foods:
    print(db_name)
    
    df_impacts: pd.DataFrame = calculate_all_impacts(
        db_name,
        methods = simapro_methods,
        activity_fields = {
            "Activity_name": "name",
            "Activity_SimaPro_name": "SimaPro name",
            "Activity_categories": "categories",
            "Activity_unit": "unit",
            "Activity_location": "location"
        }
    )

    impacts_foods += df_impacts.to_dict("records")


df_2: pd.DataFrame = pd.DataFrame(impacts_foods)
df_2.to_csv(output_path / "comparison_updated_background.csv")

df_2["Method_standardized"] = [LCIA_mapping.get(m, "") for m in list(df_2["Method"])]
df_2.query("Method_standardized != ''").to_csv(output_path / "comparison_updated_background_filtered.xlsx")

#%% Get LCI emission contribution

used_codes_in_xml: dict = {m["Activity_code"]: True for m in dfs_impacts["LCA_results_ecoinvent_xml"]}
used_codes_in_openlca: dict = {m["Activity_code"]: True for m in dfs_impacts["LCA_results_ecoinvent_openlca"]}
ecoinvent_simapro_inventories_equal_to_xml = [m for m in ecoinvent_simapro_inventories if used_codes_in_xml.get(m["code"], False)]
ecoinvent_simapro_inventories_equal_to_openlca = [m for m in ecoinvent_simapro_inventories if used_codes_in_openlca.get(m["code"], False)]

if len(ecoinvent_simapro_inventories_equal_to_xml) != len(ecoinvent_xml_inventories):
    raise ValueError("Length of simapro and xml ecoinvent databases are different: {} vs. {}".format(len(ecoinvent_simapro_inventories_equal_to_xml), len(ecoinvent_xml_inventories)))

if len(ecoinvent_simapro_inventories_equal_to_openlca) != len(ecoinvent_openlca_inventories):
    raise ValueError("Length of xml and openlca ecoinvent databases are different: {} vs. {}".format(len(ecoinvent_simapro_inventories_equal_to_openlca), len(ecoinvent_openlca_inventories)))


# Run LCA calculation
bio_used_1: pd.DataFrame = extract_LCI_exchanges(
    acts = ecoinvent_simapro_inventories_equal_to_xml,
    db_name = "ecoinvent_SimaPro",
    chunk_size = len(ecoinvent_simapro_inventories_equal_to_xml)
)
bio_used_2: pd.DataFrame = extract_LCI_exchanges(
    acts = ecoinvent_xml_inventories,
    db_name = "ecoinvent_XML",
    chunk_size = len(ecoinvent_xml_inventories)
)
bio_used_22: pd.DataFrame = extract_LCI_exchanges(
    acts = ecoinvent_xml_inventories_migrated,
    db_name = "ecoinvent_XML_migrated",
    chunk_size = len(ecoinvent_xml_inventories_migrated)
)
bio_used_222: pd.DataFrame = extract_LCI_exchanges(
    acts = ecoinvent_openlca_inventories,
    db_name = "ecoinvent_openLCA",
    chunk_size = len(ecoinvent_openlca_inventories)
)
bio_used_3: pd.DataFrame = extract_LCI_exchanges(
    acts = agribalyse_simapro_inventories,
    db_name = "agribalyse_SimaPro",
    chunk_size = len(agribalyse_simapro_inventories)
)
bio_used_4: pd.DataFrame = extract_LCI_exchanges(
    acts = agribalyse_updated_simapro_inventories,
    db_name = "agribalyse_SimaPro_updated",
    chunk_size = len(agribalyse_updated_simapro_inventories)
)
bio_used_5: pd.DataFrame = extract_LCI_exchanges(
    acts = wfldb_simapro_inventories,
    db_name = "wfldb_SimaPro",
    chunk_size = len(wfldb_simapro_inventories)
)
bio_used_6: pd.DataFrame = extract_LCI_exchanges(
    acts = wfldb_updated_simapro_inventories,
    db_name = "wfldb_SimaPro_updated",
    chunk_size = len(wfldb_updated_simapro_inventories)
)
bio_used_7: pd.DataFrame = extract_LCI_exchanges(
    acts = salca_simapro_inventories,
    db_name = "salca_SimaPro",
    chunk_size = len(salca_simapro_inventories)
)
bio_used_8: pd.DataFrame = extract_LCI_exchanges(
    acts = salca_updated_simapro_inventories,
    db_name = "salca_SimaPro_updated",
    chunk_size = len(salca_updated_simapro_inventories)
)
bio_used_9: pd.DataFrame = extract_LCI_exchanges(
    acts = agrifootprint_simapro_inventories,
    db_name = "agrifootprint_SimaPro",
    chunk_size = len(agrifootprint_simapro_inventories)
)
bio_used_10: pd.DataFrame = extract_LCI_exchanges(
    acts = agrifootprint_updated_simapro_inventories,
    db_name = "agrifootprint_SimaPro_updated",
    chunk_size = len(agrifootprint_updated_simapro_inventories)
)

bio_used: list[pd.DataFrame] = [
    bio_used_1,
    bio_used_2,
    bio_used_22,
    bio_used_222,
    bio_used_3,
    bio_used_4,
    bio_used_5,
    bio_used_6,
    bio_used_7,
    bio_used_8,
    bio_used_9,
    bio_used_10
]

df_bio_used: pd.DataFrame = pd.DataFrame(pd.concat(bio_used))
dcts: list[dict] = [bw2data.Database(m["Flow_database"]).get(m["Flow_code"]) for idx, m in df_bio_used.iterrows()]
df_bio_used["Flow_name"] = [m["name"] for m in dcts]
df_bio_used["Flow_categories"] = [m["categories"] for m in dcts]
df_bio_used["Flow_location"] = [m["location"] for m in dcts]
df_bio_used["Flow_unit"] = [m["unit"] for m in dcts]

df_bio_used.to_excel(output_path / "biosphere_flows_per_database.xlsx")


