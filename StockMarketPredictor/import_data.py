import argparse
from data_store import import_csv
p=argparse.ArgumentParser(); p.add_argument("kind",choices=["bars","documents"]); p.add_argument("ticker"); p.add_argument("path"); a=p.parse_args(); import_csv(a.path,a.kind,a.ticker); print("Imported into user dataset; supplied availability times retained.")
