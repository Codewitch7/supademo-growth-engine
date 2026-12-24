import React, {useEffect, useState} from 'react'

export default function Resource(){
 const slug=location.pathname.split('/')[2]
 const [resource,setResource]=useState(null)
 useEffect(()=>{fetch('/api/resources').then(r=>r.json()).then(items=>setResource(items[slug]||null))},[slug])
 if(!resource)return <main className="mx-auto max-w-3xl p-8">Resource unavailable. <a href="/" className="underline">Return to Growth Studio</a></main>
 return <main className="mx-auto max-w-3xl px-5 py-12"><p className="text-xs font-bold uppercase tracking-widest text-teal-800">Independent portfolio guide</p><h1 className="mt-4 font-serif text-5xl">{resource.title}</h1><p className="mt-5 text-slate-600">A practical worksheet for reviewing your own workflow. Campaign content is a hypothesis, not a claim about Supademo performance.</p><ol className="mt-10 space-y-4">{resource.steps.map((step,i)=><li key={step} className="flex gap-4 rounded-xl border bg-white p-5"><span className="font-serif text-2xl text-teal-800">{i+1}</span><span>{step}</span></li>)}</ol><a href="/" className="mt-10 inline-block font-semibold text-teal-800 underline">Explore the growth case study</a></main>
}
