"""Reproducible analysis for India AI Open - Zippto Night Owl.
Run from repository root: python src/analyze.py
"""
from pathlib import Path
import zipfile, json
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW_ZIP = ROOT / 'data/raw/zippto_night_owl_v1.1.zip'
OUT = ROOT / 'data/processed'
OUT.mkdir(parents=True, exist_ok=True)
LAUNCH = pd.Timestamp('2026-09-28 00:00:00')

with zipfile.ZipFile(RAW_ZIP) as z:
    orders = pd.read_csv(z.open('orders.csv'))
    customers = pd.read_csv(z.open('customers.csv'))
    stores = pd.read_csv(z.open('stores.csv'))
    riders = pd.read_csv(z.open('riders.csv'))
    assignments = pd.read_csv(z.open('experiment_assignment.csv'))
    cost_sheet = json.loads(z.read('cost_sheet.json'))
    rider_costs = pd.read_csv(z.open('cost_rider_by_hour.csv'))

raw_rows = len(orders)
raw_test_rows = int(orders['is_test'].astype(bool).sum())
raw_utc_rows = int(orders['created_at'].astype(str).str.endswith('Z').sum())
full_duplicate_rows = int(orders.duplicated().sum())
duplicate_order_rows_removed = int(orders['order_id'].duplicated().sum())

# Order IDs are the transaction key. Keep the first occurrence and report all removed rows.
orders = orders.drop_duplicates(subset=['order_id'], keep='first').copy()
test_rows_after_dedup = int(orders['is_test'].astype(bool).sum())
orders['is_test'] = orders['is_test'].astype(bool)
orders = orders.loc[~orders['is_test']].copy()

# Source data contract: timestamps ending in Z are UTC; timestamps without an offset are IST.
def to_ist(value):
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        return ts.tz_convert('Asia/Kolkata').tz_localize(None)
    return ts
orders['created_ist'] = pd.to_datetime(orders['created_at'].map(to_ist))

city_map = {
    'bengaluru':'Bengaluru', 'bangalore':'Bengaluru', 'blr':'Bengaluru',
    'mumbai':'Mumbai', 'bombay':'Mumbai',
    'gurugram':'Gurugram', 'gurgaon':'Gurugram',
    'hyderabad':'Hyderabad', 'hyd':'Hyderabad'
}
orders['city_clean'] = orders['city'].astype(str).str.strip().str.lower().map(city_map)
if orders['city_clean'].isna().any():
    raise ValueError('Unmapped city values found: ' + str(orders.loc[orders.city_clean.isna(),'city'].unique()))
orders['hour'] = orders['created_ist'].dt.hour
orders['date_ist'] = orders['created_ist'].dt.strftime('%Y-%m-%d')
orders['is_night'] = orders['hour'].between(0,3)
orders['since_launch'] = orders['created_ist'].ge(LAUNCH)

# Separate refunds and map them to the original delivered order for time-band attribution.
refunds = orders.loc[orders.status.eq('REFUNDED')].copy()
refunds['base_order_id'] = refunds['order_id'].str.replace(r'-R$', '', regex=True)
delivered = orders.loc[orders.status.eq('DELIVERED')].copy()
original_lookup = delivered.set_index('order_id')[['created_ist','city_clean','customer_id','store_id']]
refunds['original_created_ist'] = refunds['base_order_id'].map(original_lookup['created_ist'])
refunds['original_city'] = refunds['base_order_id'].map(original_lookup['city_clean'])
refunds['original_customer_id'] = refunds['base_order_id'].map(original_lookup['customer_id'])
refunds['original_store_id'] = refunds['base_order_id'].map(original_lookup['store_id'])
refunds['original_since_launch'] = refunds['original_created_ist'].ge(LAUNCH)
refunds['original_is_night'] = pd.to_datetime(refunds['original_created_ist']).dt.hour.between(0,3)

# Delivered order analysis, all 16 weeks and since launch.
delivered['rider_cost'] = delivered['hour'].map(rider_costs.set_index('hour')['rider_cost_per_order']).astype(float)
delivered['net_revenue'] = cost_sheet['gross_margin_on_goods'] * (delivered['gmv'] - delivered['discount']) + delivered['delivery_fee']
delivered['packaging_cost'] = cost_sheet['packaging_cost_per_order']
delivered['contribution_before_store'] = delivered['net_revenue'] - delivered['rider_cost'] - delivered['packaging_cost']

since = delivered.loc[delivered['since_launch']].copy()
refund_since = refunds.loc[refunds['original_since_launch']].copy()

# Night store cost: every night-enabled store incurs the fixed cost, even if it receives zero orders.
night_enabled = stores.loc[stores['night_enabled'].astype(bool)].copy()
last_date = since['created_ist'].max().normalize()
night_dates = pd.date_range(LAUNCH.normalize(), last_date, freq='D')
store_nights_total = len(night_enabled) * len(night_dates)
fixed_night_store_cost = store_nights_total * cost_sheet['night_store_cost_per_store_per_night_inr']
night_orders = since.loc[since['is_night']].copy()
night_store_order_counts = night_orders.groupby(['store_id','date_ist'])['order_id'].transform('count')
night_orders['allocated_store_cost'] = cost_sheet['night_store_cost_per_store_per_night_inr'] / night_store_order_counts
# For per-city/night-order economics, charge each city all its night-enabled store-nights.
night_enabled_by_city = night_enabled.groupby('city')['store_id'].nunique().to_dict()
night_orders['store_city'] = night_orders['store_id'].map(stores.set_index('store_id')['city'])

night_total_cm = (night_orders['net_revenue'].sum() - night_orders['rider_cost'].sum()
                  - night_orders['packaging_cost'].sum() - fixed_night_store_cost)
night_cm_per_order = night_total_cm / len(night_orders)
day_orders = since.loc[~since['is_night']]
day_cm_per_order = day_orders['contribution_before_store'].mean()

# Refund metrics are attributed to the original order's city and night/day band.
net_gmv_by_city = since.groupby('city_clean')['gmv'].sum().sub(
    refund_since.groupby('original_city')['gmv'].sum(), fill_value=0).sort_values(ascending=False)

# Q1-Q12 answer set.
q = {}
q['1'] = {'answer': int(len(delivered)), 'unit':'delivered orders', 'note':'After order_id deduplication and test-order exclusion; all 16 weeks.'}
q['2'] = {'answer': {k: round(float(v),2) for k,v in net_gmv_by_city.items()}, 'unit':'INR net GMV', 'note':'Since launch; refunds linked to original order city.'}
q['3'] = {'answer': round(float(since['is_night'].mean()*100),2), 'unit':'%', 'note':f"{int(since['is_night'].sum())} night orders / {len(since)} delivered orders since launch."}
q['4'] = {'answer': {'night':round(float(night_orders['gmv'].mean()),2),'day':round(float(day_orders['gmv'].mean()),2)}, 'unit':'INR AOV (GMV)', 'note':'Delivered orders since launch.'}
q['5'] = {'answer': {'night':round(float((night_orders['delivered_minutes']<=night_orders['promised_minutes']).mean()*100),2),'day':round(float((day_orders['delivered_minutes']<=day_orders['promised_minutes']).mean()*100),2)}, 'unit':'% on time', 'note':'Delivered within promised minutes.'}
q['6'] = {'answer': {'night':round(float(night_cm_per_order),2),'day':round(float(day_cm_per_order),2)}, 'unit':'INR contribution margin/order', 'note':f'Night includes all {store_nights_total} enabled store-nights, including zero-order nights; day excludes night store fixed costs.'}
city_night_cm = {}
for city, group in night_orders.groupby('city_clean'):
    fixed = night_enabled_by_city.get(city,0) * len(night_dates) * cost_sheet['night_store_cost_per_store_per_night_inr']
    cm = (group['net_revenue'].sum()-group['rider_cost'].sum()-group['packaging_cost'].sum()-fixed)/len(group)
    city_night_cm[city] = round(float(cm),2)
q['7'] = {'answer': min(city_night_cm, key=city_night_cm.get), 'unit':'city', 'note':'Night contribution margin/order by city: '+str(city_night_cm)}
night_customer_counts = night_orders.groupby('customer_id')['order_id'].nunique()
q['8'] = {'answer': round(float((night_customer_counts.ge(2).mean())*100),2), 'unit':'%', 'note':f"{int(night_customer_counts.ge(2).sum())} of {len(night_customer_counts)} night customers placed 2+ night orders."}
refund_night = refund_since.loc[refund_since['original_is_night'],'gmv'].abs().sum()
refund_day = refund_since.loc[~refund_since['original_is_night'],'gmv'].abs().sum()
q['9'] = {'answer': {'night':round(float(refund_night/night_orders['gmv'].sum()*100),2),'day':round(float(refund_day/day_orders['gmv'].sum()*100),2)}, 'unit':'% of GMV refunded', 'note':'Refunds attributed to original delivered order time band.'}
q['10'] = {'answer': duplicate_order_rows_removed, 'unit':'duplicate rows removed', 'note':f'{full_duplicate_rows} were exact full-row duplicates; additional repeated order IDs were also removed by order_id.'}
q['11'] = {'answer': raw_utc_rows, 'unit':'raw rows with UTC Z suffix', 'note':'Converted to IST before time-band classification.'}

# Experiment: per assigned user night delivered orders after launch, including zero-order users.
assignments['experiment_group'] = assignments['experiment_group'].str.strip().str.lower()
night_counts = night_orders.groupby('customer_id')['order_id'].nunique()
exp = assignments[['customer_id','experiment_group']].copy()
exp['night_orders'] = exp['customer_id'].map(night_counts).fillna(0).astype(int)
exp_summary = exp.groupby('experiment_group').agg(assigned_users=('customer_id','nunique'),night_orders=('night_orders','sum'),orders_per_user=('night_orders','mean'),users_with_night_order=('night_orders',lambda s:int((s>0).sum())))
night_exp_econ = night_orders.merge(assignments[['customer_id','experiment_group']],on='customer_id',how='inner').copy()
night_exp_econ['cm_after_store_cost'] = night_exp_econ['net_revenue'] - night_exp_econ['rider_cost'] - night_exp_econ['packaging_cost'] - night_exp_econ['allocated_store_cost']
exp_economics = night_exp_econ.groupby('experiment_group').agg(night_order_aov=('gmv','mean'),night_order_cm_per_order=('cm_after_store_cost','mean'),night_order_net_revenue=('net_revenue','mean')).round(2).to_dict(orient='index')
fd = float(exp_summary.loc['free_delivery','orders_per_user']); ctl = float(exp_summary.loc['control','orders_per_user'])
lift = (fd/ctl-1)*100 if ctl else np.nan
# Welch test and 95% CI for orders/user difference; report uncertainty, not just lift.
from scipy import stats
free_vals = exp.loc[exp.experiment_group.eq('free_delivery'),'night_orders'].to_numpy()
control_vals = exp.loc[exp.experiment_group.eq('control'),'night_orders'].to_numpy()
welch = stats.ttest_ind(free_vals, control_vals, equal_var=False)
diff = float(free_vals.mean()-control_vals.mean())
se = float(np.sqrt(free_vals.var(ddof=1)/len(free_vals)+control_vals.var(ddof=1)/len(control_vals)))
va = free_vals.var(ddof=1)/len(free_vals); vb = control_vals.var(ddof=1)/len(control_vals)
df_w = float((va+vb)**2/(va**2/(len(free_vals)-1)+vb**2/(len(control_vals)-1)))
crit = float(stats.t.ppf(0.975,df_w))
ci = [diff-crit*se,diff+crit*se]
q['12'] = {'answer': {'free_delivery_orders_per_assigned_user':round(fd,4),'control_orders_per_assigned_user':round(ctl,4),'lift_pct':round(float(lift),2),'difference_orders_per_user':round(diff,4),'difference_95pct_ci':[round(float(ci[0]),4),round(float(ci[1]),4)],'welch_p_value':float(welch.pvalue)}, 'unit':'night delivered orders per assigned user; % lift', 'note':{'user_metrics':exp_summary.to_dict(orient='index'),'order_economics':exp_economics}}

# Weekly experiment trend to inspect novelty/fade over time.
night_exp = night_orders[['customer_id','created_ist','order_id']].merge(assignments[['customer_id','experiment_group']],on='customer_id',how='inner')
night_exp['week_start'] = night_exp['created_ist'].dt.to_period('W-SUN').dt.start_time
weekly_counts = night_exp.groupby(['week_start','experiment_group']).size().rename('night_orders').reset_index()
weekly_users = assignments.groupby('experiment_group')['customer_id'].nunique().to_dict()
weekly_counts['assigned_users'] = weekly_counts['experiment_group'].map(weekly_users)
weekly_counts['orders_per_assigned_user'] = weekly_counts['night_orders']/weekly_counts['assigned_users']
weekly_counts.to_csv(OUT/'experiment_weekly.csv',index=False)

# Save data and evidence tables.
delivered.to_csv(OUT/'cleaned_delivered_orders.csv',index=False)
refunds.to_csv(OUT/'cleaned_refunds.csv',index=False)
exp.to_csv(OUT/'experiment_user_level.csv',index=False)
with open(OUT/'answers.json','w') as f: json.dump(q,f,indent=2)
with open(OUT/'quality_report.json','w') as f:
    json.dump({'raw_rows':raw_rows,'duplicate_order_rows_removed':duplicate_order_rows_removed,'exact_duplicate_rows':full_duplicate_rows,'utc_timestamp_rows':raw_utc_rows,'raw_test_rows':raw_test_rows,'test_rows_removed_after_dedup':test_rows_after_dedup,'rows_after_dedup_and_test_exclusion':len(orders),'delivered_orders_all_weeks':len(delivered),'delivered_orders_since_launch':len(since),'refund_rows':len(refunds),'refund_rows_linked_to_original_delivered_order':int(refunds['original_created_ist'].notna().sum()),'unmapped_city_rows':int(orders['city_clean'].isna().sum()),'night_enabled_stores':len(night_enabled),'nights_in_launch_window':len(night_dates),'store_nights_charged':store_nights_total,'fixed_night_store_cost_inr':fixed_night_store_cost,'experiment_difference_orders_per_user':diff,'experiment_difference_95pct_ci':ci,'experiment_welch_p_value':float(welch.pvalue)},f,indent=2)
exp_summary.reset_index().to_csv(OUT/'experiment_summary.csv',index=False)
print(json.dumps({'answers':q,'quality':json.loads((OUT/'quality_report.json').read_text())},indent=2))
