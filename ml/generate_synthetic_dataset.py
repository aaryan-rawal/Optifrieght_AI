"""Generate reproducible, explicitly simulated OptiFreight training scenarios.

Creates 100,000 eligible post-delivery backhaul candidate scenarios by default.
All outcomes are synthetic simulation labels, never observed operational truth.
"""
from __future__ import annotations
import argparse, json, hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "DATASETS" / "synthetic"
SEED = 20261125
CITIES = [
 ("Delhi","Delhi",28.6139,77.2090),("Mumbai","Maharashtra",19.0760,72.8777),
 ("Pune","Maharashtra",18.5204,73.8567),("Ahmedabad","Gujarat",23.0225,72.5714),
 ("Jaipur","Rajasthan",26.9124,75.7873),("Lucknow","Uttar Pradesh",26.8467,80.9462),
 ("Kanpur","Uttar Pradesh",26.4499,80.3319),("Agra","Uttar Pradesh",27.1767,78.0081),
 ("Indore","Madhya Pradesh",22.7196,75.8577),("Bhopal","Madhya Pradesh",23.2599,77.4126),
 ("Hyderabad","Telangana",17.3850,78.4867),("Bengaluru","Karnataka",12.9716,77.5946),
 ("Chennai","Tamil Nadu",13.0827,80.2707),("Kolkata","West Bengal",22.5726,88.3639),
 ("Surat","Gujarat",21.1702,72.8311),("Nagpur","Maharashtra",21.1458,79.0882),
 ("Gurugram","Haryana",28.4595,77.0266),("Noida","Uttar Pradesh",28.5355,77.3910),
 ("Coimbatore","Tamil Nadu",11.0168,76.9558),("Vadodara","Gujarat",22.3072,73.1812),
]
CATEGORIES = ["FMCG","Agriculture","Automotive parts","Textiles","Electronics","Pharmaceuticals","Industrial goods","Packaging","Construction materials"]

def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def main(
    n=100000,
    seed=SEED,
    output_dir=OUT,
    dataset_version="optifreight-synthetic-v1.0",
    off_route_extra_distance_cap_km=20.0,
):
 if n % 10: raise SystemExit('Scenario count must be divisible by 10 (10 candidates per trip).')
 if not np.isfinite(off_route_extra_distance_cap_km) or off_route_extra_distance_cap_km <= 0:
  raise SystemExit('Off-route extra-distance cap must be a positive finite number.')
 output_dir=Path(output_dir).expanduser().resolve()
 if output_dir.exists() and any(output_dir.iterdir()):
  raise SystemExit(f'Refusing to overwrite non-empty dataset directory: {output_dir}')
 label_version=dataset_version.rsplit('-',1)[-1]
 rng=np.random.default_rng(seed); trips=n//10
 # One candidate group per trip; unique trip-level entities prevent cross-split leakage.
 trip_idx=np.repeat(np.arange(trips),10); row=np.arange(n)
 trip_ids=np.array([f'SIM-TRIP-{i:07d}' for i in trip_idx])
 candidate_no=np.tile(np.arange(10),trips)
 vehicle_ids=np.array([f'SIM-VEH-{i:07d}' for i in trip_idx])
 driver_ids=np.array([f'SIM-DRV-{i:07d}' for i in trip_idx])
 corridor_ids=np.array([f'SIM-COR-{i:07d}' for i in trip_idx])
 cargo_ids=np.array([f'SIM-CARGO-{i:08d}' for i in row])
 origin_idx=rng.integers(0,len(CITIES),trips); dest_idx=(origin_idx+rng.integers(1,len(CITIES),trips))%len(CITIES)
 pick_idx=(origin_idx+rng.integers(1,len(CITIES),trips))%len(CITIES); drop_idx=dest_idx.copy()
 origins=[CITIES[i] for i in origin_idx]; dests=[CITIES[i] for i in dest_idx]
 pickups=[CITIES[i] for i in pick_idx]; drops=[CITIES[i] for i in drop_idx]
 # Scenario candidate features: all generated candidates have passed hard eligibility;
 # optional off-route excursion is capped at the configured total distance.
 capacity=np.repeat(rng.choice([5000,7500,9000,12000,15000,18000,22000],trips),10).astype(float)
 weight=np.minimum(rng.uniform(500,9000,n),capacity*rng.uniform(.15,.94,n))
 utilization=weight/capacity
 route_dist=np.repeat(rng.uniform(120,1800,trips),10)
 budget_fraction=np.where(
  route_dist<=1000,
  0.25,
  np.where(route_dist>=1500,0.35,0.25+0.10*(route_dist-1000)/500),
 )
 distance_budget=route_dist*budget_fraction
 active_time_budget=(route_dist/45*60)*budget_fraction
 excursion_speed=rng.uniform(25,55,n)
 waiting_minutes=rng.uniform(0,18,n)
 max_extra_distance=np.minimum(
  off_route_extra_distance_cap_km,
  np.minimum(distance_budget,np.maximum(0,(active_time_budget-waiting_minutes)*excursion_speed/60)),
 )
 extra_dist=rng.uniform(0,max_extra_distance,n)
 delivery_on_route=rng.random(n) >= 0.15
 extra_active=extra_dist/excursion_speed*60 + waiting_minutes
 pickup_offset=rng.uniform(0,route_dist*.88,n)
 drop_offset=np.minimum(route_dist,pickup_offset+rng.uniform(5,route_dist*.45,n))
 slack=rng.uniform(30,720,n)
 diesel=rng.uniform(88,108,n)
 mileage=rng.uniform(3.0,5.5,n) # km/litre
 toll_rate=rng.uniform(1.0,3.5,n)
 fuel_cost=(extra_dist/mileage)*diesel
 toll_cost=extra_dist*toll_rate
 driver_cost=extra_active*rng.uniform(1.5,4.5,n)
 handling_cost=rng.uniform(100,1800,n)
 incremental_cost=np.maximum(0,fuel_cost+toll_cost+driver_cost+handling_cost+rng.normal(0,90,n))
 freight_revenue=weight*rng.uniform(2.2,8.5,n)
 net=np.maximum(-5000,freight_revenue-incremental_cost)
 # Four owner-approved components, each on a 0-100 scale; final label is their minimum.
 completion=np.clip(96 - extra_dist*.38 - np.maximum(0,utilization-.82)*38 + rng.normal(0,8,n),5,100)
 punctuality=np.clip(98 - extra_active*.12 - np.maximum(0,90-slack)*.20 - extra_dist*.30 + rng.normal(0,9,n),0,100)
 baseline_budget=np.maximum(250,incremental_cost+rng.uniform(150,1600,n))
 cost_eff=np.clip(100*baseline_budget/(baseline_budget+incremental_cost),0,100)
 quality=np.clip(97 - rng.uniform(0,24,n) - np.maximum(0,weight/capacity-.85)*45 + rng.normal(0,6,n),0,100)
 label_score=np.minimum.reduce([completion,punctuality,cost_eff,quality])
 # Delay target: nonnegative minutes, driven by time slack, excursion and congestion-like random effects.
 congestion=rng.gamma(2.0,12.0,n)
 delay=np.maximum(0, congestion + extra_active*.32 + np.maximum(0,120-slack)*.18 + rng.normal(0,18,n))
 # Event times are strictly increasing by trip group, UTC-aware, and source timezone is retained.
 base=datetime(2024,1,1,tzinfo=timezone.utc)
 trip_times=[(base+timedelta(minutes=i*20)).isoformat().replace('+00:00','Z') for i in range(trips)]
 observed=np.array([trip_times[i] for i in trip_idx])
 source_record=np.array([f'SIM-REC-{i:08d}' for i in row])
 frame=pd.DataFrame({
  'scenario_id':[f'SIM-SCENARIO-{i:08d}' for i in row], 'trip_id':trip_ids,'candidate_id':[f'SIM-CAND-{i:08d}' for i in row],
  'vehicle_id':vehicle_ids,'driver_id':driver_ids,'cargo_id':cargo_ids,'route_corridor_id':corridor_ids,
  'primary_origin_city':[origins[i][0] for i in trip_idx], 'primary_origin_state':[origins[i][1] for i in trip_idx],
  'primary_destination_city':[dests[i][0] for i in trip_idx], 'primary_destination_state':[dests[i][1] for i in trip_idx],
  'pickup_city':[pickups[i][0] for i in trip_idx], 'pickup_state':[pickups[i][1] for i in trip_idx],
  'drop_city':[drops[i][0] for i in trip_idx], 'drop_state':[drops[i][1] for i in trip_idx],
  'cargo_category':rng.choice(CATEGORIES,n), 'cargo_weight_kg':weight,'available_payload_kg':capacity,
  'payload_utilization':utilization,'extra_distance_km':extra_dist,'extra_active_minutes':extra_active,
  'extra_distance_budget_km':distance_budget,'extra_active_time_budget_minutes':active_time_budget,
  'pickup_offset_km':pickup_offset,'drop_offset_km':drop_offset,'original_route_distance_km':route_dist,
  'net_contribution_inr':net,'pickup_window_slack_minutes':slack,'diesel_price_inr_per_litre':diesel,
  'vehicle_efficiency_km_per_litre':mileage,'estimated_incremental_fuel_cost_inr':fuel_cost,
  'estimated_incremental_toll_cost_inr':toll_cost,'estimated_incremental_driver_cost_inr':driver_cost,
  'estimated_handling_cost_inr':handling_cost,'freight_revenue_inr':freight_revenue,
  'completion_component_score':completion,'punctuality_component_score':punctuality,
  'cost_efficiency_component_score':cost_eff,'fulfilment_quality_component_score':quality,
  'label_score':label_score,'delay_minutes':delay,'incremental_cost_inr':incremental_cost,
  'observed_at':observed,'timestamp_source_timezone':['Asia/Kolkata']*n,
  'source_type':['simulated']*n,'source_dataset':[dataset_version]*n,'source_record_id':source_record,
  'simulation_seed':seed,'candidate_group_size':[10]*n,'candidate_index_in_trip':candidate_no,
  'hard_eligibility_passed':[True]*n,'delivery_on_planned_route':delivery_on_route,
  'off_route_exception_enabled':~delivery_on_route,'off_route_extra_distance_cap_km':[off_route_extra_distance_cap_km]*n,
 })
 output_dir.mkdir(parents=True,exist_ok=True)
 master=output_dir/'simulated_backhaul_scenarios.csv'; frame.to_csv(master,index=False,float_format='%.5f')
 common=['trip_id','vehicle_id','driver_id','cargo_id','route_corridor_id','observed_at','timestamp_source_timezone','source_type','source_dataset','source_record_id']
 features=['cargo_weight_kg','available_payload_kg','payload_utilization','extra_distance_km','extra_active_minutes','pickup_offset_km','drop_offset_km','original_route_distance_km','net_contribution_inr','pickup_window_slack_minutes']
 a=frame[features+['label_score']+common].copy(); b=frame[[x for x in features if x!='net_contribution_inr']+['delay_minutes','incremental_cost_inr']+common].copy()
 a.to_csv(output_dir/'model_a_labeled.csv',index=False,float_format='%.5f'); b.to_csv(output_dir/'model_b_labeled.csv',index=False,float_format='%.5f')
 label_a=f'''# Model A simulated label definition — {label_version}\n\nSource: explicitly simulated OptiFreight scenarios; not observed freight outcomes.\nTarget: `label_score`, score points on an approved 0–100 scale.\n\nFor each candidate, generate four simulated component outcomes, each clipped to [0,100]: (1) verified-completion proxy, (2) punctuality proxy, (3) cost-efficiency proxy, and (4) fulfilment-quality proxy. The training label is the minimum of the four components: `label_score = min(completion_component_score, punctuality_component_score, cost_efficiency_component_score, fulfilment_quality_component_score)`. The components are simulation proxies, not measured verification.\n\nCandidates are generated as hard-eligibility-passed post-delivery backhaul options. Simulated off-route excursions are capped at {off_route_extra_distance_cap_km:g} km total extra distance. Ten candidates belong to each trip; ranking is within `trip_id`. Cancellation/disputed/missing-outcome cases are not simulated in this version.\n'''
 label_b=f'''# Model B simulated label definition — {label_version}\n\nSource: explicitly simulated OptiFreight scenarios; not observed freight outcomes.\nTargets: `delay_minutes` (minutes) and `incremental_cost_inr` (INR).\n\n`delay_minutes` is a nonnegative simulated additional delay outcome generated from synthetic congestion, extra active time, pickup-window slack, and stochastic noise. `incremental_cost_inr` is the simulated nonnegative incremental cost ledger: incremental fuel cost + incremental toll cost + incremental driver time cost + handling cost + stochastic cost noise, floored at zero. Cost components are retained in the scenario master file.\n\nModel B uses the serving contract's risk features and intentionally excludes `net_contribution_inr`. Each row is one candidate scenario nested within a trip. Off-route extra distance is capped at {off_route_extra_distance_cap_km:g} km total. These are simulated outcomes, not actual observed same-event route re-entry or accounting records.\n'''
 (output_dir/'approved_model_a_labels.md').write_text(label_a,encoding='utf-8'); (output_dir/'approved_model_b_labels.md').write_text(label_b,encoding='utf-8')
 config={'dataset_version':dataset_version,'scenario_count':n,'trip_count':trips,'candidates_per_trip':10,'seed':seed,'source_type':'simulated','feature_schema_version':'1.0','model_a_formula':'minimum of completion, punctuality, cost-efficiency, fulfilment-quality components','off_route_extra_distance_cap_km':off_route_extra_distance_cap_km,'trip_budget_multiplier_rule':'same piecewise rule used by backend/app/domain/rules.py','candidate_distance_and_active_time_within_trip_budgets':True,'currency':'INR','timezone':'Asia/Kolkata','time_range_utc':{'start':trip_times[0],'end':trip_times[-1]},'city_pool':[c[0] for c in CITIES],'note':'Synthetic demonstration/training data only; not real-world performance evidence.'}
 (output_dir/'generation_config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
 manifest={'dataset_version':config['dataset_version'],'scenario_count':n,'trip_count':trips,'candidates_per_trip':10,'source_type':'simulated','feature_schema_version':'1.0','files':{p.name:{'rows':n if p.suffix=='.csv' else None,'sha256':sha(p),'bytes':p.stat().st_size} for p in [master,output_dir/'model_a_labeled.csv',output_dir/'model_b_labeled.csv',output_dir/'approved_model_a_labels.md',output_dir/'approved_model_b_labels.md',output_dir/'generation_config.json']},'label_semantics':'synthetic simulation proxies; not observed outcomes'}
 (output_dir/'dataset_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 print(json.dumps({'output_dir':str(output_dir),'dataset_version':dataset_version,'off_route_extra_distance_cap_km':off_route_extra_distance_cap_km,'scenarios':n,'trips':trips,'master_bytes':master.stat().st_size,'model_a_bytes':(output_dir/'model_a_labeled.csv').stat().st_size,'model_b_bytes':(output_dir/'model_b_labeled.csv').stat().st_size,'label_score_min':float(label_score.min()),'label_score_max':float(label_score.max()),'delay_min':float(delay.min()),'delay_max':float(delay.max()),'cost_min':float(incremental_cost.min()),'cost_max':float(incremental_cost.max())},indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('--scenarios',type=int,default=100000); p.add_argument('--seed',type=int,default=SEED); p.add_argument('--output-dir',default=str(OUT)); p.add_argument('--dataset-version',default='optifreight-synthetic-v1.0'); p.add_argument('--off-route-extra-distance-cap-km',type=float,default=20.0); args=p.parse_args(); main(args.scenarios,args.seed,args.output_dir,args.dataset_version,args.off_route_extra_distance_cap_km)
