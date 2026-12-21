from pathlib import Path
import json
import pandas as pd
import streamlit as st
import plotly.express as px

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/processed'
st.set_page_config(page_title='Night Owl Profitability Intelligence',page_icon='🌙',layout='wide')
st.title('🌙 Night Owl Profitability Intelligence')
st.caption('Zippto | Late-night delivery economics, customer behaviour and experiment readout')
if not (DATA/'answers.json').exists():
    st.error('Processed data not found. Run `python src/analyze.py` from the repository root first.')
    st.stop()
answers=json.loads((DATA/'answers.json').read_text())
orders=pd.read_csv(DATA/'cleaned_delivered_orders.csv',parse_dates=['created_ist'])
orders=orders[orders['since_launch']==True].copy()
orders['period']=orders['is_night'].map({True:'Night (00:00–03:59 IST)',False:'Day'})
city_options=['All cities']+sorted(orders.city_clean.unique().tolist())
city=st.sidebar.selectbox('City',city_options)
if city!='All cities': orders=orders[orders.city_clean==city]
period=st.sidebar.multiselect('Time band',orders.period.unique().tolist(),default=orders.period.unique().tolist())
orders=orders[orders.period.isin(period)]

c1,c2,c3,c4=st.columns(4)
c1.metric('Delivered orders',f"{len(orders):,}")
c2.metric('GMV',f"₹{orders.gmv.sum()/100000:.2f}L")
c3.metric('Average order value',f"₹{orders.gmv.mean():,.0f}")
on_time=(orders.delivered_minutes<=orders.promised_minutes).mean()*100
c4.metric('On-time delivery',f'{on_time:.1f}%')

left,right=st.columns(2)
with left:
    st.subheader('Orders by hour (IST)')
    hourly=orders.groupby('hour').size().reindex(range(24),fill_value=0).rename('orders').reset_index()
    st.plotly_chart(px.bar(hourly,x='hour',y='orders',labels={'hour':'Hour of day','orders':'Delivered orders'}),use_container_width=True)
with right:
    st.subheader('GMV by city')
    citygmv=orders.groupby('city_clean',as_index=False).gmv.sum().sort_values('gmv',ascending=False)
    st.plotly_chart(px.bar(citygmv,x='city_clean',y='gmv',labels={'city_clean':'City','gmv':'GMV (INR)'}),use_container_width=True)

st.subheader('Night vs day operating metrics')
metrics=[]
for label,g in orders.groupby('period'):
    metrics.append({'Time band':label,'Orders':len(g),'AOV (₹)':g.gmv.mean(),'On-time %':(g.delivered_minutes<=g.promised_minutes).mean()*100,'Avg rider cost (₹)':g.rider_cost.mean(),'Avg contribution before store cost (₹)':g.contribution_before_store.mean()})
st.dataframe(pd.DataFrame(metrics).round(2),use_container_width=True,hide_index=True)

st.subheader('Official 12-question analysis')
for n in map(str,range(1,13)):
    a=answers[n]
    with st.expander(f"Q{n} · {a['unit']}"):
        st.write(a['answer'])
        st.caption(a['note'])

st.info('Interpretation note: the dashboard filters are descriptive. The experiment readout must be evaluated at assigned-customer level, retaining users with zero night orders.')
st.caption('Prepared from the supplied India AI Open Zippto Night Owl v1.1 dataset. Amounts are INR.')
