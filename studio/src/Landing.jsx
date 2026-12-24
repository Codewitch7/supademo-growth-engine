import React, {useEffect, useState} from 'react'

const api=async(path,body)=>{const response=await fetch('/api'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw new Error(data.error||'Local API error');return data}
const id=(storage,key)=>{let value=storage.getItem(key);if(!value){value=crypto.randomUUID();storage.setItem(key,value)}return value}
const usd=value=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(value)
function Input({label,value,onChange,type='number',step='1',min='0',required=false}){return <label className="block text-sm font-medium text-slate-700">{label}<input className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 focus:border-teal-700 focus:outline-none" type={type} step={step} min={min} value={value} required={required} onChange={e=>onChange(e.target.value)}/></label>}

export default function Landing(){
  const params=new URLSearchParams(location.search)
  const campaign=params.get('campaign')||null, asset=params.get('asset')||null
  const utm={source:params.get('utm_source')||'',medium:params.get('utm_medium')||'',campaign:params.get('utm_campaign')||'',term:params.get('utm_term')||'',content:params.get('utm_content')||''}
  const visitor=id(localStorage,'growth_visitor'), session=id(sessionStorage,'growth_session')
  const [variant,setVariant]=useState(null),[message,setMessage]=useState(''),[result,setResult]=useState(null)
  const [input,setInput]=useState({monthly_visitors:'5000',monthly_live_demos:'80',average_demo_minutes:'30',hourly_team_cost:'75',replaceable_share:'0.35'})
  const [includeConversion,setIncludeConversion]=useState(false),[conversion,setConversion]=useState({incremental_conversion_rate:'0.001',revenue_per_conversion:'1000'})
  const [contact,setContact]=useState({email:'',company:'',name:'',role:'Marketing',company_size:'11-50',marketing_consent:false,self_reported_source:'unknown'})
  const field=(key,value)=>setInput(data=>({...data,[key]:value}))
  const contactField=(key,value)=>setContact(data=>({...data,[key]:value}))
  useEffect(()=>{let active=true;api('/experiment/assign',{visitor_id:visitor}).then(async assigned=>{
    if(!active)return
    setVariant(assigned.variant)
    const eventId=`landing:${session}:${campaign||'direct'}`
    if(!sessionStorage.getItem(eventId)){
      await api('/events',{event_id:eventId,event_type:'landing_viewed',visitor_id:visitor,session_id:session,campaign_id:campaign,asset_id:asset,utm,variant:assigned.variant,experiment_id:'calculator_soft_gate',consent_state:'unknown'})
      sessionStorage.setItem(eventId,'1')
    }
  }).catch(error=>setMessage(error.message));return()=>{active=false}},[])
  const track=(event_type,consent_state='unknown')=>api('/events',{event_type,visitor_id:visitor,session_id:session,campaign_id:campaign,asset_id:asset,utm,variant,experiment_id:'calculator_soft_gate',consent_state})
  const calculate=async()=>{try{
    await track('calculator_started')
    const payload={...input,...(includeConversion?{conversion_scenario:conversion}:{})}
    const value=await api('/calculator',payload)
    setResult(value)
    await track('calculator_completed')
    setMessage('Your result is ready. Contact details are optional.')
  }catch(error){setMessage(error.message)}}
  const submit=async event=>{event.preventDefault();try{
    await track('cta_clicked',contact.marketing_consent?'granted':'not_granted')
    await api('/leads',{...contact,visitor_id:visitor,session_id:session,campaign_id:campaign,asset_id:asset,utm,variant,experiment_id:'calculator_soft_gate',source:utm.source||'direct',problem:'repetitive product demos'})
    setMessage('Contact saved in this local portfolio demo. No email was sent.')
    contactField('email','')
  }catch(error){setMessage(error.message)}}
  const button='rounded-xl bg-teal-900 px-5 py-3 text-sm font-semibold text-white hover:bg-teal-950'
  return <div className="min-h-screen bg-[#f7f8f6] text-slate-900">
    <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-6">
      <span className="font-serif text-2xl font-semibold text-teal-900">Demo Revenue Leakage</span>
      <span className="text-xs font-bold uppercase tracking-[.18em] text-teal-700">Independent portfolio demonstration</span>
    </header>
    <main className="mx-auto grid max-w-6xl gap-8 px-5 pb-16 pt-10 lg:grid-cols-[1.05fr_.95fr]">
      <div>
        <span className="rounded-full bg-teal-50 px-3 py-1 text-xs font-bold uppercase tracking-widest text-teal-800">Free planning calculator</span>
        <h1 className="mt-5 font-serif text-5xl leading-tight md:text-6xl">What could repetitive demos be costing your team in capacity?</h1>
        <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-600">Estimate team time that might be recovered if some live walkthroughs became useful self-service buyer education.</p>
        <div className="mt-9 rounded-2xl border border-teal-100 bg-teal-50 p-5 text-sm leading-relaxed text-teal-950"><b>Ungated result</b><p className="mt-1">Use your own assumptions. Results appear before any optional contact form. This is capacity planning, not measured cash savings.</p></div>
        <p className="mt-8 text-xs leading-relaxed text-slate-500">This project is independent and is not affiliated with or endorsed by Supademo. It uses no Supademo internal product or revenue data.</p>
      </div>
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm md:p-8">
        <h2 className="font-serif text-2xl">Estimate your capacity</h2>
        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <Input label="Monthly website visitors" value={input.monthly_visitors} onChange={value=>field('monthly_visitors',value)}/>
          <Input label="Monthly live demos" value={input.monthly_live_demos} onChange={value=>field('monthly_live_demos',value)}/>
          <Input label="Average demo duration (minutes)" value={input.average_demo_minutes} onChange={value=>field('average_demo_minutes',value)}/>
          <Input label="Fully loaded team cost per hour (USD)" value={input.hourly_team_cost} onChange={value=>field('hourly_team_cost',value)}/>
          <Input label="Potentially replaceable demo share (0–1)" step="0.01" value={input.replaceable_share} onChange={value=>field('replaceable_share',value)}/>
        </div>
        <label className="mt-5 flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={includeConversion} onChange={event=>setIncludeConversion(event.target.checked)}/>Add an optional conversion scenario</label>
        {includeConversion&&<div className="mt-3 grid gap-4 rounded-xl bg-slate-50 p-4 sm:grid-cols-2">
          <Input label="Incremental conversion rate (0–1)" step="0.0001" value={conversion.incremental_conversion_rate} onChange={value=>setConversion(data=>({...data,incremental_conversion_rate:value}))}/>
          <Input label="Revenue per conversion (USD)" value={conversion.revenue_per_conversion} onChange={value=>setConversion(data=>({...data,revenue_per_conversion:value}))}/>
        </div>}
        <button className={`${button} mt-6`} onClick={calculate}>Calculate my result</button>
        {result&&<div className="mt-7 border-t border-slate-200 pt-6">
          <p className="text-xs font-bold uppercase tracking-widest text-teal-800">Modeled result · visible without a form</p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div><p className="font-serif text-4xl">{result.potential_hours_recovered_annual.toFixed(1)}</p><p className="mt-1 text-sm text-slate-500">potential hours annually</p></div>
            <div><p className="font-serif text-4xl">{usd(result.annual_capacity_value)}</p><p className="mt-1 text-sm text-slate-500">annual capacity value, not cash savings</p></div>
          </div>
          {result.optional_conversion_scenario&&<div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4"><p className="text-xs font-bold uppercase tracking-wider text-amber-800">Separate conversion scenario</p><p className="mt-1 font-serif text-2xl">{usd(result.optional_conversion_scenario.incremental_revenue_expected_annual)}</p><p className="text-xs text-amber-900">Modeled incremental revenue; not added to capacity value.</p></div>}
          <details className="mt-5 text-sm"><summary className="cursor-pointer font-semibold">Formulas, assumptions and limits</summary><ul className="mt-2 list-disc space-y-1 pl-5 text-slate-600">{result.formulas.map(formula=><li key={formula}>{formula}</li>)}</ul><p className="mt-3 text-slate-500">{result.limitations}</p></details>
          <div className="mt-7 rounded-xl bg-slate-50 p-5"><h3 className="font-serif text-xl">{variant==='variant'?'Optional next step: discuss your result':'Want to discuss your estimate?'}</h3><p className="mt-1 text-xs text-slate-500">Your result is already available. Contact details and marketing consent are optional.</p>
            <form className="mt-4 space-y-3" onSubmit={submit}><div className="grid gap-3 sm:grid-cols-2">
              <Input label="Work email" type="email" value={contact.email} onChange={value=>contactField('email',value)} required/>
              <Input label="Company" type="text" value={contact.company} onChange={value=>contactField('company',value)} required/>
              <Input label="Name" type="text" value={contact.name} onChange={value=>contactField('name',value)}/>
              <label className="text-sm font-medium text-slate-700">Role<select className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5" value={contact.role} onChange={event=>contactField('role',event.target.value)}>{['Marketing','Sales','Growth','Product','Revenue Operations','Other'].map(x=><option key={x}>{x}</option>)}</select></label>
              <label className="text-sm font-medium text-slate-700">Company size<select className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5" value={contact.company_size} onChange={event=>contactField('company_size',event.target.value)}>{['1-10','11-50','51-200','201-1000','1000+'].map(x=><option key={x}>{x}</option>)}</select></label>
            </div><label className="block text-sm font-medium text-slate-700">How did you first hear about this? (optional)<select className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5" value={contact.self_reported_source} onChange={event=>contactField('self_reported_source',event.target.value)}><option value="unknown">Prefer not to say</option><option value="ai_recommendation">AI recommendation</option><option value="reddit_community">Reddit or community</option><option value="word_of_mouth">Word of mouth</option><option value="linkedin">LinkedIn</option><option value="search_engine">Search engine</option><option value="newsletter">Newsletter</option><option value="other">Other</option></select></label><label className="flex items-start gap-2 text-xs text-slate-600"><input className="mt-0.5" type="checkbox" checked={contact.marketing_consent} onChange={event=>contactField('marketing_consent',event.target.checked)}/>I optionally consent to marketing follow-up in this local demonstration. No real email will be sent.</label><button className={button} type="submit">Save optional contact locally</button></form>
          </div>
        </div>}
        {message&&<p className="mt-4 rounded-lg bg-teal-50 p-3 text-sm text-teal-900" role="status">{message}</p>}
      </section>
    </main>
  </div>
}
