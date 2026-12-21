import csv, re, io, base64
from pathlib import Path
from decimal import Decimal
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent
with (ROOT/'template.csv').open(encoding='utf-8-sig',newline='') as f:
    HEAD=list(csv.reader(f))[:2]
H=HEAD[1]; N=len(H)
LANGS='en de it jp tw cn'.split()
LANGS_PLUS=LANGS+['all']
CATS=dict(zip('power-module power-bead molded-inductor common-mode-chokes pfc-chokes resonant-inductor transformer flat-wire-inductor drum-inductor toroidal-inductor rod-chokes ferrite-bead emi-filter small-signal-inductor boost-storage-inductor reactor wireless-charging-coil power-cube'.split(), ['Power Module','Power Bead','Molded Inductor','Common Mode Choke','PFC Choke','Resonant Inductor','Transformer','Flat Wire Inductor','Drum Inductor','Toroidal Inductor','Rod Choke','Ferrite Bead','EMI Filter','Small Signal Inductor','Boost & Storage Inductor','Reactor','Wireless Charging Coil','Power Cube']))
BLANK={'quantity_per_reel','test_freqmhz','application','note','special_note'}
SKIP='(ignore)'; PN='Part Number'; L='inductance_l_uH'; D='dcr25c_mw'; T='inductance_tolerance'; DESC='description'
FIELDS=list(dict.fromkeys([SKIP,PN,'Inductance (nH)','Inductance (uH)','Inductance (mH)','DCR (Ohm)','DCR (mOhm)','Current (rated A)','dcr25c_mwtolerance']+[x for x in H[19:] if x not in BLANK|{DESC,'construction','pdf_document_name'}]))

MANUAL_PROFILES = {
  "power-module": {
    "defaults": [
      "vin",
      "vout",
      "iout",
      "imaxamps"
    ],
    "choices": [
      "vin",
      "vout",
      "iout",
      "imaxamps"
    ]
  },
  "power-bead": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat2amps_25c_drop_20",
      "isat6amps_100c_drop_20",
      "irmsamps_dt40c",
      "isat4amps_75c_drop_20"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat2amps_25c_drop_20",
      "isat6amps_100c_drop_20",
      "irmsamps_dt40c",
      "isat4amps_75c_drop_20",
      "irmsamps_dt20c",
      "irmsamps_dt35c",
      "isat1amps_25c_drop_10",
      "isat3amps_45c_drop_20",
      "isat5amps_85c_drop_20",
      "isat7amps_105c_drop_20",
      "isat8amps_125c_drop_20",
      "isat9amps_150c_drop_20",
      "isat10amps_25c_drop_30",
      "isat11amps_75c_drop_30",
      "isat12amps_100c_drop_30",
      "isat13amps_125c_drop_30",
      "isat14amps_25c_drop_35",
      "frequency",
      "i_rate_amps_drop_25_or_t_40c",
      "irmsamps_dt25c",
      "Current (rated A)"
    ]
  },
  "molded-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat2amps_25c_drop_20",
      "isat11amps_75c_drop_30",
      "frequency",
      "lead_spacing_typical_in_mm",
      "dcr1_24_3mw_max",
      "isat16amps_25drop_40",
      "Current (rated A)"
    ]
  },
  "common-mode-chokes": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "impedance_ferrite_bead",
      "frequency",
      "rated_voltagevdc",
      "insulationresistancem_ohmmin",
      "i_rate_amps_drop_25_or_t_40c",
      "irmsamps_dt40c"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "impedance_ferrite_bead",
      "frequency",
      "rated_voltagevdc",
      "insulationresistancem_ohmmin",
      "i_rate_amps_drop_25_or_t_40c",
      "irmsamps_dt40c",
      "irmsamps_dt35c",
      "isat2amps_25c_drop_20",
      "inductance_balance_maxmh",
      "turns_ratio",
      "irmsamps_dt25c",
      "dcr1_24_3mw_max",
      "vrate_v",
      "imaxamps",
      "Current (rated A)"
    ]
  },
  "pfc-chokes": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat10amps_25c_drop_30",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat10amps_25c_drop_30",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "isat1amps_25c_drop_10",
      "isat12amps_100c_drop_30",
      "inductor_diameter_max",
      "Current (rated A)"
    ]
  },
  "resonant-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat11amps_75c_drop_30",
      "isat12amps_100c_drop_30"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat11amps_75c_drop_30",
      "isat12amps_100c_drop_30",
      "isat2amps_25c_drop_20",
      "rated_voltagevdc",
      "Current (rated A)"
    ]
  },
  "transformer": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "turns_ratio",
      "leakage_inductancemh",
      "rated_voltagevdc",
      "insertion_loss_measurement_db",
      "irmsamps_dt40c"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "turns_ratio",
      "leakage_inductancemh",
      "rated_voltagevdc",
      "insertion_loss_measurement_db",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "isat6amps_100c_drop_20",
      "impedance_ferrite_bead",
      "frequency",
      "idc_max_ferrite_beadmamps",
      "Current (rated A)"
    ]
  },
  "flat-wire-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "isat10amps_25c_drop_30",
      "imaxampsdt100c"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "isat10amps_25c_drop_30",
      "imaxampsdt100c",
      "irmsamps_dt20c",
      "isat1amps_25c_drop_10",
      "isat3amps_45c_drop_20",
      "isat4amps_75c_drop_20",
      "isat6amps_100c_drop_20",
      "isat8amps_125c_drop_20",
      "isat12amps_100c_drop_30",
      "frequency",
      "rated_voltagevdc",
      "qmin",
      "Current (rated A)"
    ]
  },
  "drum-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "inductor_diameter_max",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat1amps_25c_drop_10"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "inductor_diameter_max",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat1amps_25c_drop_10",
      "irmsamps_dt20c",
      "isat2amps_25c_drop_20",
      "isat6amps_100c_drop_20",
      "isat14amps_25c_drop_35",
      "isat15amps_105c_drop_35",
      "frequency",
      "i_rate_amps_drop_25_or_t_40c",
      "i_max_amps_drop_20_t_30c",
      "dcr1_24_3mw_max",
      "Current (rated A)"
    ]
  },
  "toroidal-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat14amps_25c_drop_35"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat14amps_25c_drop_35",
      "isat1amps_25c_drop_10",
      "isat2amps_25c_drop_20",
      "isat10amps_25c_drop_30",
      "Current (rated A)"
    ]
  },
  "rod-chokes": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "qmin",
      "frequency",
      "imaxampsdt100c",
      "irmsamps_dt40c"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "qmin",
      "frequency",
      "imaxampsdt100c",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "Current (rated A)"
    ]
  },
  "ferrite-bead": {
    "defaults": [
      "DCR (mOhm)",
      "inductance_tolerance",
      "impedance_ferrite_bead",
      "frequency",
      "idc_max_ferrite_beadmamps",
      "smd_case_size",
      "irmsamps_dt40c"
    ],
    "choices": [
      "DCR (mOhm)",
      "inductance_tolerance",
      "impedance_ferrite_bead",
      "frequency",
      "idc_max_ferrite_beadmamps",
      "smd_case_size",
      "irmsamps_dt40c"
    ]
  },
  "emi-filter": {
    "defaults": [
      "rated_voltagevdc",
      "vrate_v",
      "vwithstanding_v",
      "imaxamps",
      "insertion_loss_measurement_db"
    ],
    "choices": [
      "rated_voltagevdc",
      "vrate_v",
      "vwithstanding_v",
      "imaxamps",
      "insertion_loss_measurement_db",
      "isat1amps_25c_drop_10"
    ]
  },
  "small-signal-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "qmin",
      "smd_case_size",
      "irmsamps_dt20c",
      "irmsamps_dt40c"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "srfmhzmin",
      "qmin",
      "smd_case_size",
      "irmsamps_dt20c",
      "irmsamps_dt40c",
      "isat1amps_25c_drop_10",
      "isat14amps_25c_drop_35",
      "Current (rated A)"
    ]
  },
  "boost-storage-inductor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat2amps_25c_drop_20"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat10amps_25c_drop_30",
      "isat2amps_25c_drop_20",
      "isat1amps_25c_drop_10",
      "Current (rated A)"
    ]
  },
  "reactor": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat10amps_25c_drop_30",
      "isat2amps_25c_drop_20",
      "isat14amps_25c_drop_35"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "isat10amps_25c_drop_30",
      "isat2amps_25c_drop_20",
      "isat14amps_25c_drop_35",
      "irmsamps_dt40c",
      "inductor_diameter_max",
      "irmsamps_dt10",
      "irmsamps_dt30",
      "isat16amps_25drop_40",
      "Current (rated A)"
    ]
  },
  "wireless-charging-coil": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "qmin",
      "frequency",
      "inductor_diameter_max"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "qmin",
      "frequency",
      "inductor_diameter_max"
    ]
  },
  "power-cube": {
    "defaults": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20"
    ],
    "choices": [
      "Inductance (nH)",
      "DCR (mOhm)",
      "inductance_tolerance",
      "irmsamps_dt40c",
      "isat2amps_25c_drop_20",
      "isat1amps_25c_drop_10",
      "isat6amps_100c_drop_20",
      "isat10amps_25c_drop_30",
      "Current (rated A)"
    ]
  }
}
MANUAL_EXTRA = ("vin", "vout", "iout")
MANUAL_RANGES = {"vin", "vout", "iout", "frequency"}
MANUAL_TEXT = {"turns_ratio", "smd_case_size"}
NUM=r'\d+(?:\.\d+)?'
IMAGE_BASE_URL='https://www.itg-electronics.com/upload/catalog_import_multiphoto_pic/'


def numeric(s):
    s=str(s).strip().replace(',','')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)',s): raise ValueError('Invalid numeric value: '+s)
    n=Decimal(s)
    if n<0: raise ValueError('Negative specification: '+s)
    return n


def fmt(v):
    return format(v.normalize(),'f') if v else '0'


def disp(v):
    s=fmt(v); return s if '.' in s else s+'.0'


def tol(s):
    s=str(s).strip().translate(str.maketrans('＋－／％−','+-/%-'))
    s=re.sub(r'^\s*(?:±|\+\s*/\s*-)\s*','',s).strip()
    if re.fullmatch(r'\d+(?:\.\d+)?\s*%?',s): return s.rstrip('%').strip()
    return ''


def series_tolerance_range(value):
    """An unsigned series span, never a tolerance for an individual part."""
    match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*[%％]?\s*[-~～–—]\s*(\d+(?:\.\d+)?)\s*[%％]?\s*',str(value))
    if not match: return ''
    lo,hi=map(Decimal,match.groups())
    if lo>=hi: return ''
    return fmt(lo)+'%-'+fmt(hi)+'%'


def asymmetric_source(text):
    t=text.translate(str.maketrans('＋－／％−','+-/%-'))
    n=r'\d+(?:\.\d+)?'
    return bool(re.search(r'(?:\+\s*'+n+r'\s*%?\s*[/,~;]?\s*-\s*'+n+r'\s*%|-\s*'+n+r'\s*%?\s*[/,~;]?\s*\+\s*'+n+r'\s*%)',t))


def discover(text):
    s=re.search(r'(?im)^\s*([A-Z][A-Z0-9-]*\d[A-Z0-9-]*)\s+Series\b',text)
    series=s.group(1) if s else ''
    rev=re.search(r'(?i)Revision\s+([A-Z0-9]+(?:\.[A-Z0-9]+)?)',text)
    con='SMD' if re.search(r'\bSMD\b',text,re.I) and not re.search(r'\bDIP\b',text,re.I) else 'DIP' if re.search(r'\bDIP\b|through[- ]hole',text,re.I) and not re.search(r'\bSMD\b',text,re.I) else ''
    ft=re.search(r'(?i)foot\s*print\s*[:=]?\s*('+NUM+r')\s*[x×]\s*('+NUM+r')\s*mm',text)
    if not ft: ft=re.search(r'(?i)('+NUM+r')\s*[x×]\s*('+NUM+r')\s*mm\s*foot\s*print',text)
    ht=re.search(r'(?i)('+NUM+r')\s*mm\s*(?:max\.?\s*)?height',text)
    ts=set(re.findall(r'(?:±|\+/-)\s*('+NUM+r')\s*%',text))
    return dict(series=series,rev=rev.group(1) if rev else '',construction=con,length=ft.group(1) if ft else '',width=ft.group(2) if ft else '',height=ht.group(1) if ht else '',tolerance=next(iter(ts)) if len(ts)==1 and not asymmetric_source(text) else '')


def extract_features(text):
    m=re.search(r'(?is)Features?\s+of\s+[^\n:]+:?\s*(.*?)\n\s*(?:2\.\s*)?Electrical\s+Characteristics?',text)
    if m:
        # The PDF sorter uses leading spaces to encode horizontal position.
        return '\n'.join(line.lstrip() for line in m.group(1).strip().splitlines())
    return ''


def parse_grid(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip(): continue
        rows.append([x.strip() for x in line.split('\t')] if '\t' in line else line.split())
    if not rows: raise ValueError('No table rows. Paste tab-separated data or enter rows manually.')
    width=max(map(len,rows))
    if any(len(r)!=width for r in rows): raise ValueError('Inconsistent column count. Use tabs for empty cells; review the source table.')
    return rows


def extract_rows(text, series):
    out=[]
    for line in text.splitlines():
        line=line.strip().strip('|').replace('|',' ')
        p=line.split()
        if len(p)<2 or not re.fullmatch(r'[A-Za-z][A-Za-z0-9._/-]*\d[A-Za-z0-9._/-]*',p[0]): continue
        if series and not p[0].upper().startswith(series.upper()): continue
        if p[0].lower()==series.lower(): continue
        if not all(re.fullmatch(r'[±+\-]?(?:\d+(?:\.\d*)?|\.\d+)%?|[-—]',x) for x in p[1:]): continue
        if p not in out: out.append(p)
    return out


def current_definitions(*texts):
    """Resolve explicit current definitions, per Isat label; never assume defaults."""
    import unicodedata
    sat={}; rise=set()
    label=r'Isat\s*\d*'
    group=rf'({label}(?:\s*(?:[,;&/、]|and)\s*{label})*)'
    # Bound each definition to its own note, not the next test condition.
    end=r'\n\s*\d+\s*[.)]\s*|\b(?:Isat\s*\d*|Irms\s*\d*)\s*[:：]'
    for text in texts:
        text=unicodedata.normalize('NFKC',text).replace('Ԩ','°C')
        sections=re.split(r'(?i)\bNotes?\s*[:：]',text)
        for section in sections[1:] or sections:
            for m in re.finditer(rf'(?is)\b{group}\s*[:：]\s*',section):
                body=re.split(end,section[m.end():m.end()+600],maxsplit=1,flags=re.I)[0]
                if not re.search(r'(?i)\binductance\b',body): continue
                drops=re.findall(r'(?i)(?:drop|decreas\w*|reduc\w*|roll[ -]?off)\s*(?:(?:approximately|approx\.?|about|by|of|to)\s*)*(\d+)\s*%',body)
                drops+=re.findall(r'(?i)(\d+)\s*%\s*(?:inductance\s*)?(?:drop|decreas\w*|reduc\w*|roll[ -]?off)',body)
                if not drops: continue
                for k in re.findall(r'(?i)Isat\s*(\d*)',m.group(1)):
                    sat.setdefault(k,set()).update(int(x) for x in drops if 0<int(x)<100)
            for m in re.finditer(r'(?is)\bIrms\s*\d*\s*[:：]\s*',section):
                body=re.split(end,section[m.end():m.end()+600],maxsplit=1,flags=re.I)[0]
                for v in re.findall(r'(?i)temperature\s+rise\s*(?:(?:of|approximately|approx\.?|about|by|at)\s*)*(\d+)\s*(?:°\s*C|C\b|℃|Ԩ|(?=\s*without\b))',body):
                    if 0<int(v)<200: rise.add(int(v))
    return sat,rise


def normalize_current_heading(header):
    """Strip only descriptive prefixes immediately followed by their current label."""
    return re.sub(
        r'(?i)^\s*(?:Saturation\s+Current\s+(?=Isat(?=\s|\d|\(|$))|'
        r'Heat\s+Rating\s+Current\s+(?=Irms(?=\s|\d|\(|$)))',
        '', header,
    )


def current_target(header,sat,rise):
    import unicodedata
    norm=normalize_current_heading(unicodedata.normalize('NFKC',header).replace('Ԩ','°C'))
    m=re.match(r'(?i)\s*Isat\s*(\d*)',norm)
    if m:
        # A generic Isat definition may apply, but never override a conflict.
        vals=sat.get(m.group(1),set()) | sat.get('',set())
        temp=re.search(r'@\s*(\d+)\s*°?\s*C\b',norm,re.I)
        if len(vals)==1 and temp:
            drop=next(iter(vals)); t=temp.group(1)
            suffix=f'_{t}c_drop_{drop}'
            matches=[k for k in FIELDS if k.startswith('isat') and k.endswith(suffix)]
            if t=='25' and drop==40 and 'isat16amps_25drop_40' in FIELDS: matches.append('isat16amps_25drop_40')
            if len(matches)==1: return matches[0],f'Notes: ΔL {drop}%'
    elif re.match(r'(?i)\s*Irms',norm) and len(rise)==1:
        dt=next(iter(rise)); keys=[k for k in (f'irmsamps_dt{dt}c',f'irmsamps_dt{dt}') if k in FIELDS]
        if len(keys)==1: return keys[0],f'Notes: ΔT {dt}°C'
    return SKIP,'Notes: verify manually / 請確認定義'


def series_part(name, series):
    # Accept explicit A/B/C or other alphanumeric variants in the electrical table.
    return bool(series and re.fullmatch(re.escape(series)+r'[A-Z0-9]*-[A-Za-z0-9][A-Za-z0-9._/-]*',name))


def electrical_text_rows(text, series):
    # Never scan chart pages or treat axis labels as electrical specifications.
    m=re.search(r'(?is)\bElectrical\s+Characteristics?\b(.*?)(?=\bMechanical\s+Dimensions?\b|\bInductance\s+Characteristics?\b|\bNotes?\s*:|\Z)',text)
    if not m: return []
    rows=extract_rows(re.sub(r',\s*(?=\d+(?:\.\d+)?\s*%)',' ',m.group(1)),series)
    return [r for r in rows if len(r)>=4 and series_part(r[0],series)]


def split_ocl_tolerance(rows, mapping, header):
    """Separate row-specific symmetric OCL tolerance, preserving ambiguous values for review."""
    i=next((j for j,k in enumerate(mapping) if k.startswith('Inductance (')),None)
    if i is None or T in mapping: return rows,mapping,header
    pct=r'\s*,?\s*(?:±|\+\s*/\s*-)?\s*('+NUM+r')\s*%\s*'
    if i+1<len(mapping) and mapping[i+1]==SKIP and not header[i+1].strip():
        vals=[re.fullmatch(pct,r[i+1]) for r in rows]
        if any(vals) and all(m or not r[i+1].strip() for m,r in zip(vals,rows)):
            mapping[i+1]=T; header[i+1]='OCL Tolerance (%)'
            for m,r in zip(vals,rows): r[i+1]=m.group(1) if m else ''
            return rows,mapping,header
    combined=[re.fullmatch(r'\s*('+NUM+r')\s*[,;]\s*(?:±|\+\s*/\s*-)?\s*('+NUM+r')\s*%\s*',r[i]) for r in rows]
    if any(combined) and all(m or re.fullmatch(NUM,r[i]) for m,r in zip(combined,rows)):
        header.append('OCL Tolerance (%)'); mapping.append(T)
        for m,r in zip(combined,rows):
            if m: r[i]=m.group(1)
            r.append(m.group(2) if m else '')
    return rows,mapping,header


def header_without_footnote(page, table, col, header):
    """Strip only numeric superscripts actually present in the PDF header."""
    try:
        cell=table.rows[0].cells[col]
        if not cell: return header
        import fitz
        box=fitz.Rect(cell)
        box.y0-=3
        spans=[sp for block in page.get_text('dict')['blocks'] for line in block.get('lines',[]) for sp in line['spans']]
        for sp in spans:
            label=sp['text'].strip()
            if sp['flags'] & 1 or not re.fullmatch(r'(?i)(?:OCL|DCR|Isat\s*\d*|Irms\s*\d*)',label): continue
            rect=fitz.Rect(sp['bbox'])
            if not box.contains(fitz.Point((rect.x0+rect.x1)/2,(rect.y0+rect.y1)/2)): continue
            for fn in spans:
                fr=fitz.Rect(fn['bbox']); digit=fn['text'].strip()
                if fn['flags'] & 1 and re.fullmatch(r'\d+',digit) and abs(fr.x0-rect.x1)<3 and abs(fr.y0-rect.y0)<6:
                    return re.sub(r'^\s*'+re.escape(label)+r'\s*'+re.escape(digit)+r'(?=\s|\(|$)',label,header,count=1,flags=re.I)
    except (AttributeError,KeyError,IndexError,TypeError,ValueError):
        pass
    return header



def recover_isat_label(col, headers, cleaned, sat):
    """Restore a raised ordinal only if corroborated by the table and Notes."""
    heading = re.compile(r'^\s*Isat\s*(\d*)\s*\(A\)\s*@\s*(\d+)\s*(?:°?\s*C|℃|Ԩ)\s*$', re.I)
    candidate = heading.fullmatch(headers[col])
    stripped = heading.fullmatch(cleaned[col])
    if not candidate or not stripped or not candidate[1] or stripped[1] or candidate[2] != stripped[2]:
        return cleaned[col]
    # A separate "L @ IsatN" column explicitly names the same ordinal.
    if not any(re.match(rf'^\s*L\s*@\s*Isat\s*{candidate[1]}\b', h, re.I) for h in headers):
        return cleaned[col]
    group = []
    for i, h in enumerate(cleaned):
        if re.match(r'^\s*Isat\b|^\s*Isat\d', h, re.I):
            m = heading.fullmatch(headers[i] if i == col else h)
            if not m or not m[1]:
                return cleaned[col]
            group.append((m[1], m[2]))
    if (len(group) < 2 or [i for i, _ in group] != [str(n) for n in range(1, len(group) + 1)]
            or len({t for _, t in group}) != len(group)
            or not all(sat.get(i) for i, _ in group)):
        return cleaned[col]
    return headers[col]


def referenced_dimensions(text, tables, rows, mapping, headers, cfg):
    """Resolve per-part dimensions from explicit Features and electrical table values.

    Do not depend on mechanical table detection: PDF engines can split or omit it.
    Only map A/C when both value sets agree with the declared footprint and height.
    """
    indexes={}
    for i,h in enumerate(headers):
        h=re.sub(r'\s+',' ',h).strip()
        m=re.fullmatch(r'(?i)Dim\.?\s*([AC])\s*\(\s*mm\s*\)\s*Max\.?',h)
        if m:
            key=m.group(1).upper()
            if key in indexes: return
            indexes[key]=i
    if set(indexes)!={'A','C'}: return
    # Only search before the electrical section, not chart labels or pad drawings.
    features=re.split(r'(?i)\bElectrical\s+Characteristics?\b',text,maxsplit=1)[0]
    f=re.search(r'(?i)foo[td]\s*print\s*[:=]?\s*('+NUM+r')\s*[x×]\s*('+NUM+r'(?:\s*/\s*'+NUM+r')*)\s*mm',features)
    h=re.search(r'(?i)('+NUM+r'(?:\s*/\s*'+NUM+r')*)\s*mm\s*(?:max\.?\s*)?height',features)
    if not f or not h: return
    try:
        length=numeric(f.group(1)); widths={numeric(x) for x in f.group(2).split('/')}; heights={numeric(x) for x in h.group(1).split('/')}
        row_widths={numeric(r[indexes['A']]) for r in rows}; row_heights={numeric(r[indexes['C']]) for r in rows}
        if row_widths!=widths or row_heights!=heights or length<=0 or min(widths|heights)<=0: return
        mapping[indexes['A']]='dimension_wmm_max'; mapping[indexes['C']]='height_mm_max'
        cfg.update(length=fmt(length),width=fmt(max(widths)),height=fmt(max(heights)))
    except (ValueError,IndexError):
        return


DCR_HEADER = re.compile(r'(?i)^\s*(?:D\.?\s*C\.?\s+Resistance|D\.?\s*C\.?\s*R\.?)(?:\s*\d+)?\b')
DCR_TYP = re.compile(r'(?i)\b(?:typ(?:ical)?|nominal)\b')
DCR_LIMIT = re.compile(r'(?i)\b(?:max(?:imum)?|min(?:imum)?)\b')


def dcr_columns(table, cells, cleaned, start, width):
    """Use the labeled typical subcolumn only; never derive Typ from Max or a tolerance."""
    candidates, review = {}, {}
    for col in range(1, width):
        label = cleaned[col]
        context = label
        # A merged DCR heading can supply the unit to a separately ruled Typ subcolumn.
        if not DCR_HEADER.match(label) and re.match(r'(?i)^\s*(?:typ(?:ical)?|nominal|max(?:imum)?|min(?:imum)?)\b', label):
            try:
                child = next(r.cells[col] for r in table.rows[start:] if r.cells[col] is not None)
                bounds = child[0], child[2]
                for row_index in range(start):
                    for group_index, group in enumerate(table.rows[row_index].cells):
                        name = cells[row_index][group_index]
                        if (group and group_index != col and DCR_HEADER.match(name)
                                and group[0] <= bounds[0]+1 and group[2] >= bounds[1]-1
                                and group[2]-group[0] > bounds[1]-bounds[0]+1):
                            context = name + ' ' + label
            except (AttributeError, IndexError, StopIteration):
                pass
        if not DCR_HEADER.match(context):
            continue
        unit = ('DCR (mOhm)' if re.search(r'(?i)m\s*(?:[ΩΩ]|ohm)', context)
                else 'DCR (Ohm)' if re.search(r'(?i)[ΩΩ]|ohm', context) else '')
        if unit and DCR_TYP.search(context) and not DCR_LIMIT.search(context):
            candidates[col] = unit
        else:
            review[col] = 'DCR Max/Min source; Typ unavailable' if DCR_LIMIT.search(context) else 'DCR Typ not confirmed'
    if len(candidates) > 1:
        review.update({col: 'Multiple DCR Typ columns; verify winding' for col in candidates})
        candidates.clear()
    return candidates, review


def pdf_table_specs(doc, text, cfg):
    specs=[]; mechanics=[]
    part_re=re.compile(r'[A-Za-z][A-Za-z0-9._/-]*\d[A-Za-z0-9._/-]*')
    series=cfg.get('series','')
    # Try both visual reading order and original PDF content order.
    raw_text='\n'.join(p.get_text('text',sort=False) for p in doc)
    sat,rise=current_definitions(text, raw_text)
    for page in doc:
        page_text=page.get_text()
        if not re.search(r'(?i)Electrical\s+Characteristics?|Mechanical\s+Dimension',page_text):
            continue
        try:
            tables=page.find_tables().tables
        except Exception:
            tables=[]
        for table in tables:
            cells=[[str(x or '').strip() for x in row] for row in table.extract()]
            if not cells: continue
            if len(cells)>=3 and len(cells[0])>=3 and cells[0][:3]==['A','B','C'] and all(re.fullmatch(r'Max\.?',x,re.I) for x in cells[1][:3]):
                if all(re.fullmatch(NUM,x) for x in cells[2][:3]): mechanics.append(cells[2][:3])
            start=next((i for i,row in enumerate(cells) if row and row[0] and series_part(row[0],series)),None)
            if start is None or not start: continue
            width=max(len(r) for r in cells)
            header=[' '.join(row[j] for row in cells[:start] if j < len(row) and row[j]) for j in range(width)]
            if not re.search(r'(?i)part\s*(?:number|no)',header[0]): continue
            mapping=[PN]; local_tol=''; has_ocl=False
            cleaned=[header_without_footnote(page,table,col,h) for col,h in enumerate(header)]
            dcr_typ, dcr_review = dcr_columns(table, cells, cleaned, start, width)
            for col,h in enumerate(header[1:],1):
                clean=cleaned[col]
                norm=clean.replace('µ','u').replace('μ','u').replace('Ω','Ω').replace('℃','°C').replace('Ԩ','°C')
                target=SKIP
                if re.search(r'(?i)\bOCL\d*\b|^\s*Inductance\b',norm) and not re.search(r'(?i)@\s*Isat|@\s*Irms',norm):
                    u=re.search(r'(?i)\b(nH|uH|mH)\b',norm)
                    if u:
                        unit={'nh':'nH','uh':'uH','mh':'mH'}[u.group(1).lower()];target=f'Inductance ({unit})';has_ocl=True
                        ts=re.findall(r'(?:±|\+\s*/\s*-)\s*('+NUM+r')\s*%',norm)
                        if len(set(ts))==1 and len(re.findall(r'\d+(?:\.\d+)?\s*%',norm))==1 and not asymmetric_source(norm): local_tol=ts[0]
                elif col in dcr_typ:
                    target=dcr_typ[col]
                elif col in dcr_review:
                    header[col]=h+' · '+dcr_review[col]
                elif re.match(r'(?i)\s*(?:Isat|Irms)',normalize_current_heading(norm)):
                    target,evidence=current_target(norm,sat,rise)
                    if target==SKIP:
                        restored=recover_isat_label(col,header,cleaned,sat)
                        if restored!=clean:
                            target,evidence=current_target(restored,sat,rise)
                    header[len(mapping)]=h+' · '+evidence
                mapping.append(target)
            if not has_ocl: continue
            rows=[]
            for row in cells[start:]:
                rr=row+['']*(width-len(row))
                if rr and rr[0] and series_part(rr[0],series):
                    rows.append(rr[:width])
            if not rows: continue
            referenced_dimensions(text,tables,rows,mapping,header,cfg)
            if not all(k in mapping for k in ('dimension_wmm_max','height_mm_max')):
                referenced_dimensions(raw_text,tables,rows,mapping,header,cfg)
            rows,mapping,header=split_ocl_tolerance(rows,mapping,header)
            if T in mapping: local_tol=''
            specs.append((rows,mapping,header,local_tol))
    rows=[]; mapping=[]; headers=[]
    if len(specs)==1:
        rows,mapping,headers,local_tol=specs[0]
        cfg['tolerance']=local_tol
    elif specs:
        # Multiple electrical tables require manual selection.
        pass
    if len(mechanics)==1 and cfg.get('length') and cfg.get('width'):
        a,b,h=mechanics[0]
        try:
            if sorted(map(numeric,(a,b)))==sorted(map(numeric,(cfg['length'],cfg['width']))):
                cfg['height']=h
                cfg['length']=a; cfg['width']=b
        except Exception:
            pass
    return rows,mapping,headers


def setval(r,k,v):
    r[H.index(k)]=str(v)


def rating(data):
    vals=[numeric(v) for k,v in data.items() if v!='' and (re.match(r'isat\d+amps_25c_',k) or k=='isat16amps_25drop_40' or k.startswith('irmsamps_') or k=='Current (rated A)')]
    if vals:return min(vals)
    return None


def lunit(v):
    return ('mH',Decimal(1000)) if v>=1000 else ('nH',Decimal('0.001')) if v<1 else ('uH',Decimal(1))


def range_text(vals, unit='', scale=Decimal(1), descending=False):
    vals=[v for v in vals if v is not None]
    if not vals: return ''
    a,b=min(vals),max(vals)
    if a==b: return disp(a/scale)+unit
    lo,hi=(b,a) if descending else (a,b)
    return disp(lo/scale)+unit+'-'+disp(hi/scale)+unit


def child_description(data, construction, ptype):
    parts=[]
    if data.get(L,''):
        lv=numeric(data[L]); unit,scale=lunit(lv); parts.append(disp(lv/scale)+unit)
    if data.get(T,''): parts.append(data[T]+'%')
    if data.get(D,''): parts.append(disp(numeric(data[D]))+'mOhm')
    amp=rating(data)
    tail=' '.join(x for x in ([disp(amp)+'A Max'] if amp is not None else [])+[construction,ptype] if x)
    if tail: parts.append(tail)
    return ', '.join(parts)


def series_description(ds, construction, ptype, tolerance_span=''):
    parts=[]
    ls=[numeric(x[L]) for x in ds if x.get(L,'')!='']
    if ls:
        unit,scale=lunit(min(ls))
        if min(ls)<1<=max(ls)<1000: unit,scale='uH',Decimal(1)
        parts.append(range_text(ls,unit,scale))
    ts=sorted({numeric(x[T]) for x in ds if x.get(T,'')!=''})
    if tolerance_span:
        parts.append(tolerance_span)
    elif ts:
        if len(ts)==1: parts.append(fmt(ts[0])+'%')
        else: parts.append(fmt(min(ts))+'%-'+fmt(max(ts))+'%')
    dcr=[numeric(x[D]) for x in ds if x.get(D,'')!='']
    if dcr:
        if len(set(dcr))==1: parts.append(disp(dcr[0])+'mOhm')
        else: parts.append(range_text(dcr,'mOhm'))
    amps=[rating(x) for x in ds]; amps=[x for x in amps if x is not None]
    tail=' '.join(x for x in ([range_text(amps,'A',descending=True)+' Max.'] if amps else [])+[construction,ptype] if x)
    if tail: parts.append(tail)
    return ', '.join(parts)


def slug(s):
    return re.sub(r'[^a-z0-9-]+','-',s.lower()).strip('-')


def image_filename(series, rev, ext='png', dt=None):
    dt=dt or datetime.now(ZoneInfo('Asia/Taipei'))
    rev=(rev or '').strip().replace('.','_')
    if not re.fullmatch(r'[A-Za-z0-9_-]+',series or '') or not re.fullmatch(r'[A-Za-z0-9_-]+',rev): return ''
    return f'{series}_Series_REV_{rev}_{dt:%y%m%d}.{ext.lower()}'


def image_url(filename):
    return IMAGE_BASE_URL+quote(filename,safe='') if filename else ''


def required_field_errors(cfg):
    errors=[]
    for key,label in [('lang','Language'),('cat','Product category'),('construction','Construction'),('series','Series'),('filename','Original PDF'),('length','Length'),('width','Width'),('height','Height'),('rev','Revision'),('summary_desc','內頁簡述 description'),('detailed_desc','Detailed Description')]:
        if not str(cfg.get(key,'')).strip(): errors.append(label+' is required.')
    if cfg.get('tolerance') and not (tol(cfg['tolerance']) or series_tolerance_range(cfg['tolerance'])):
        errors.append('Series tolerance must be a single percentage (15) or an ascending range (10-15).')
    for key in ('length','width','height'):
        try:
            if numeric(cfg.get(key,''))<=0: errors.append(key+' must be positive.')
        except ValueError: errors.append(key+' must be positive.')
    return errors


def manual_mapping(category):
    fields=MANUAL_PROFILES.get(category, {}).get("choices",[])
    output={"Part Number",SKIP,*fields}
    if any(f.startswith('Inductance (') for f in fields):output.update(('Inductance (nH)','Inductance (uH)','Inductance (mH)'))
    if any(f.startswith('DCR (') for f in fields):output.update(('DCR (Ohm)','DCR (mOhm)'))
    return output


def manual_value(key, value):
    if key == T:
        if not tol(value):raise ValueError('Confirm a single inductance tolerance, or choose Ignore.')
        return tol(value)
    if key in MANUAL_RANGES:
        m=re.fullmatch(r'(\d+(?:\.\d+)?|\.\d+)(?:\s*[-~～–]\s*(\d+(?:\.\d+)?|\.\d+))?',value.strip())
        if not m:raise ValueError('Enter a number or a numeric range: '+key)
        low=fmt(numeric(m[1]))
        if not m[2]:return low
        if numeric(m[2])<numeric(m[1]):raise ValueError('Range must go from minimum to maximum: '+key)
        return low+'~'+fmt(numeric(m[2]))
    if key == 'turns_ratio':
        if not re.fullmatch(r'\d+(?:\.\d+)?(?::\d+(?:\.\d+)?)*',value.strip()):
            raise ValueError('Use a numeric turns ratio, e.g. 1:2.5.')
        return value.strip()
    if key == 'smd_case_size':
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.×x -]{0,35}',value.strip()):
            raise ValueError('Invalid SMD case size.')
        return value.strip()
    return fmt(numeric(value))


def manual_description(ds, construction, ptype, tolerance_span=''):
    quantified = {'vin':('Vin','V'),'vout':('Vout','V'),'iout':('Iout','A'),
                  'impedance_ferrite_bead':('Z','Ω'),'frequency':('f','MHz'),
                  'idc_max_ferrite_beadmamps':('IDC max','mA'),'imaxamps':('Imax','A'),
                  'imaxampsdt100c':('Imax @ ΔT 100°C','A'),
                  'i_rate_amps_drop_25_or_t_40c':('Rated','A'),'i_max_amps_drop_20_t_30c':('Imax','A'),
                  'rated_voltagevdc':('Rated','VDC'),'vrate_v':('Rated','V'),
                  'vwithstanding_v':('Withstand','V'),'qmin':('Q min',''),'srfmhzmin':('SRF min','MHz'),
                  'turns_ratio':('Turns ratio',''),'leakage_inductancemh':('Leakage L','mH'),
                  'insertion_loss_measurement_db':('Insertion loss','dB'),
                  'inductance_balance_maxmh':('L balance max','mH'),
                  'inductance1_2_4_3mh_min':('Winding L min','mH'),
                  'inductance_difference1_2_4_3mh_max':('Winding ΔL max','mH'),
                  'insulationresistancem_ohmmin':('Insulation resistance min','MΩ')}
    if not ds:return ''
    parts=[]
    for key,(label,unit) in quantified.items():
        vals=list(dict.fromkeys(str(row[key]) for row in ds if row.get(key) not in ('',None)))
        if not vals:continue
        out=' / '.join(vals)
        if key not in MANUAL_TEXT and all(re.fullmatch(r'\d+(?:\.\d+)?',v) for v in vals):
            out=range_text([numeric(v) for v in vals]).replace('.0-','-')
        parts.append(label+' '+out+((' '+unit) if unit else ''))
    ordinary=series_description(ds,construction,ptype,tolerance_span)
    return ', '.join(s for s in [ordinary,*parts] if s)


AEC_Q200 = re.compile(r'(?i)\bAEC[\s‐‑–—-]*Q[\s-]*200\b')
AUTO_GRADE = re.compile(r'(?i)\bautomotive[\s-]+(?:grade|qualified)\b')
CLAIM_NEGATIVE = re.compile(r'(?i)\b(?:not|non|no|pending|planned|target(?:ed)?|intended|optional|available upon request|in progress|under (?:test|qualification))\b')
CLAIM_POSITIVE = re.compile(r'(?i)\b(?:compliant|compliance|qualified|certified|meets?|conforms?)\b')


def automotive_series_short(summary, features):
    """Label only the series short description, using positive source evidence."""
    if not summary:
        return summary
    lines = [line.strip().lstrip('•*- ').strip() for line in features.splitlines()]
    supporting = [line for line in lines if not CLAIM_NEGATIVE.search(line)]
    aec = any(AEC_Q200.search(line) and (
        CLAIM_POSITIVE.search(line) or AEC_Q200.fullmatch(line.rstrip('.'))
    ) for line in supporting)
    automotive = aec or any(AUTO_GRADE.search(line) for line in supporting)
    if not automotive:
        return summary
    if not re.search(r'(?i)\bAutomotive\b', summary):
        summary, inserted = re.subn(r'(?i)\b(SMD|DIP)\b', r'Automotive \1', summary, count=1)
        if not inserted:
            summary = 'Automotive ' + summary
    if aec and not AEC_Q200.search(summary):
        summary += ', AEC-Q200'
    return summary


def derive_preview(cfg, grid, mapping, manual=False):
    base={k:fmt(numeric(cfg[j])) for k,j in [('dimension_lmm_max','length'),('dimension_wmm_max','width'),('height_mm_max','height')] if str(cfg.get(j,'')).strip()}
    if cfg.get('tolerance') and (not manual or T in mapping):
        tt=tol(cfg['tolerance'])
        if tt: base[T]=tt
    ds=[]
    for line in grid:
        data=base.copy()
        for key,value in zip(mapping,line):
            if key==SKIP or value in ('','-','—'): continue
            if key==PN: data[key]=value; continue
            if manual and key in MANUAL_RANGES|MANUAL_TEXT:
                data[key]=manual_value(key,value)
                continue
            if key==T:
                data[key]=tol(value)
                continue
            if key=='dcr25c_mwtolerance':
                data[key]=tol(value)
                continue
            if key.startswith('Inductance ('):
                data[L]=fmt(numeric(value)*{'Inductance (nH)':Decimal('.001'),'Inductance (uH)':Decimal(1),'Inductance (mH)':Decimal(1000)}[key]); continue
            if key.startswith('DCR ('):
                data[D]=fmt(numeric(value)*(1000 if key=='DCR (Ohm)' else 1)); continue
            data[key]=fmt(numeric(value)) if re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)',str(value).replace(',','')) else value
        if data.get(PN): ds.append(data)
    ptype=CATS.get(cfg.get('cat',''),'')
    span=series_tolerance_range(cfg.get('tolerance',''))
    summary=(manual_description if manual else series_description)(ds,cfg.get('construction',''),ptype,span)
    detailed=cfg.get('features','')
    summary=automotive_series_short(summary, detailed)
    return {'summary_desc': summary, 'detailed_desc': detailed, 'count': len(ds)}


def make_records(cfg,grid,mapping,manual=False):
    if cfg['lang'] not in LANGS_PLUS or cfg['cat'] not in CATS or cfg['construction'] not in ('DIP','SMD'):
        raise ValueError('Choose language, category and construction.')
    if not cfg['series'].strip() or not cfg['filename'].strip() or not cfg['filename'].lower().endswith('.pdf'):
        raise ValueError('Series and original PDF filename (including .pdf) are required.')
    if len(mapping)!=len(grid[0]) or mapping.count(PN)!=1: raise ValueError('Map exactly one Part Number column and all source columns.')
    if manual and not set(mapping)<=manual_mapping(cfg['cat']):
        raise ValueError('A field is not supported for this manual product category.')
    mapped=[x for x in mapping if x!=SKIP]
    canonical=[L if x.startswith('Inductance (') else D if x == D or x.startswith('DCR (') else x for x in mapped]
    if len(canonical)!=len(set(canonical)): raise ValueError('Duplicate target fields in mapping.')
    base={k:fmt(numeric(cfg[j])) for k,j in [('dimension_lmm_max','length'),('dimension_wmm_max','width'),('height_mm_max','height')] if cfg[j].strip()}
    warnings=[]
    raw_tol=cfg['tolerance'].strip()
    span=series_tolerance_range(raw_tol)
    if raw_tol and not span and (not manual or T in mapping):
        base[T]=tol(raw_tol)
        if not base[T]:warnings.append('Series tolerance is asymmetric or ambiguous; left blank for manual review: '+raw_tol)
    elif cfg.get('asymmetric_source'):
        warnings.append('Source contains a separately signed tolerance; verify manually. Tolerance left blank unless explicitly mapped or confirmed.')
    if cfg['rev'].strip(): base['rev_no']=cfg['rev'].strip()
    ds=[]; names=set()
    for line in grid:
        data=base.copy()
        for key,value in zip(mapping,line):
            if key==T and value in ('','-','—'):
                data[T]=''; continue
            if key==SKIP or value in ('','-','—'): continue
            if key==PN: data[key]=value; continue
            if key=='dcr25c_mwtolerance':
                t=tol(value)
                if t: data[key]=t+'%'
                else: warnings.append(f'{line[mapping.index(PN)]}: ambiguous DCR tolerance {value}; left blank.')
                continue
            if manual and key in MANUAL_RANGES|MANUAL_TEXT|{T}:
                data[key]=manual_value(key,value)
                continue
            if key==T:
                data[key]=tol(value)
                if not data[key]:warnings.append(f'{line[mapping.index(PN)]}: asymmetric or ambiguous tolerance {value}; left blank for manual review.')
                continue
            if key.startswith('Inductance ('):
                data[L]=fmt(numeric(value)*{'Inductance (nH)':Decimal('.001'),'Inductance (uH)':Decimal(1),'Inductance (mH)':Decimal(1000)}[key]);continue
            if key.startswith('DCR ('):
                data[D]=fmt(numeric(value)*(1000 if key=='DCR (Ohm)' else 1));continue
            if key in ('rev_no','marking_color','magnetics_type','keyword','picture','turns_ratio','smd_case_size'):data[key]=value;continue
            data[key]=fmt(numeric(value))
        name=data.get(PN,'')
        if not name or name.casefold() in names: raise ValueError('Missing or duplicate part number: '+name)
        names.add(name.casefold())
        missing=[L] if not data.get(L,'') else []
        if not data.get(T,'') and not span: missing.append(T)
        if rating(data) is None: missing.append('Isat @25°C / Irms / rated current')
        if missing and not manual: raise ValueError(name+': missing required '+', '.join(missing))
        ds.append(data)
    if not ds: raise ValueError('No valid product rows parsed.')
    ptype=CATS[cfg['cat']]
    if span and any(not row.get(T) for row in ds):
        warnings.append('Series tolerance range is for the series description only. Unspecified part tolerances are blank.')
    parent_summary=cfg.get('summary_desc','').strip() or (manual_description if manual else series_description)(ds,cfg['construction'],ptype,span)
    parent_detailed=cfg.get('detailed_desc','').strip() or cfg.get('features','').strip()
    parent_short=automotive_series_short(parent_summary, cfg.get('features',''))
    result=[]
    langs=LANGS if cfg['lang']=='all' else [cfg['lang']]
    parent=slug(cfg['series'])
    img_name=cfg.get('image_filename','').strip()
    for lang in langs:
        # parent
        r=['']*N
        r[:8]=[lang,'parent','',cfg['series'],parent,cfg['cat'],parent,'']
        r[12]=parent_short; r[13]=parent_detailed; r[17]=cfg['filename']
        if img_name: r[14]=image_url(img_name)
        for k,v in base.items():
            if k in H[19:] and k not in BLANK: setval(r,k,v+'%' if k==T and v else v)
        setval(r,'construction',cfg['construction']); setval(r,DESC,parent_summary)
        result.append(r)
        # children
        for data in ds:
            rr=['']*N; name=data[PN]
            rr[:8]=[lang,'child',parent,name,slug(name),cfg['cat'],parent,'']
            desc=manual_description([data],cfg['construction'],ptype) if manual else child_description(data,cfg['construction'],ptype)
            rr[12]=desc; rr[17]=cfg['filename']
            for k,v in data.items():
                if k in H[19:] and k not in BLANK: setval(rr,k,v+'%' if k==T and v else v)
            setval(rr,'construction',cfg['construction']); setval(rr,DESC,desc)
            if manual: rr.extend(data.get(k,'') for k in MANUAL_EXTRA)
            result.append(rr)
    if len({r[0]+'|'+r[4] for r in result})!=len(result): raise ValueError('Duplicate generated language/URL slugs; review part numbers/series.')
    return result,warnings


def projected_dims(length,width,height):
    Ld,Wd,Hd=map(float,[length,width,height])
    return (Ld+0.55*Wd, Hd+0.45*Wd)


def zip_pngs(items):
    from PIL import Image
    if len(items)>200: raise ValueError('Maximum 200 images per ZIP.')
    seen=set()
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for it in items:
            name=str(it['filename'])
            if not re.fullmatch(r'[A-Za-z0-9_-]+\.png',name) or name.casefold() in seen: raise ValueError('Invalid or duplicate image filename.')
            seen.add(name.casefold())
            raw=base64.b64decode(it['data'].split(',')[-1],validate=True)
            if len(raw)>=5*1024*1024: raise ValueError('PNG exceeds size limit.')
            with Image.open(io.BytesIO(raw)) as im:
                if im.format!='PNG' or im.size!=(400,300) or im.mode!='RGBA': raise ValueError('Expected 400×300 RGBA PNG.')
                im.verify()
            z.writestr(name, raw)
    return base64.b64encode(buf.getvalue()).decode('ascii')


def write_csv(path,records):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(HEAD+records)
