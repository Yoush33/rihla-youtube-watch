'use client';

import {useEffect, useState} from 'react';
import {BadgeCheck, Clock3, Coffee, EyeOff, Globe, Heart, MapPin, Phone, Star, ThumbsDown, ThumbsUp, UtensilsCrossed} from 'lucide-react';
import '../app/day-strip.css';
import {cityFood, countryFood, dailyFoodEstimate, foodPrefsEvent, halalLabels, halalRank, mapsLink, mealLabels, mealSlot, placeKey, readFoodPrefs, visiblePlaces, writeFoodPrefs,
  type FoodCity, type FoodPlace, type FoodPrefs, type HalalLevel, type Meal} from '../lib/food';
import {cityWithCountry} from '../lib/place-label';
import {cardNumber, dateText} from '../lib/trip-card';
import type {TripDay} from '../lib/trip-days';
import {AddToDayButton, type AddToDay} from './day-strip';

function useFoodPrefs():[FoodPrefs,(prefs:FoodPrefs)=>void] {
  const [prefs,setPrefs] = useState<FoodPrefs>({minHalal:'muslim_owned', hidden:[], favorites:[]});
  useEffect(()=>{
    const load = () => setPrefs(readFoodPrefs());
    load();
    globalThis.addEventListener?.(foodPrefsEvent,load);
    return () => globalThis.removeEventListener?.(foodPrefsEvent,load);
  },[]);
  return [prefs,writeFoodPrefs];
}

const price = (level?:number|null) => level ? '$'.repeat(Math.max(1,Math.min(4,level))) : null;

function PlaceCard({city, place, prefs, onPrefs, days, onAdd}: {
  city:string; place:FoodPlace; prefs:FoodPrefs; onPrefs:(prefs:FoodPrefs)=>void; days?:readonly TripDay[]; onAdd?:AddToDay;
}) {
  const key = placeKey(city,place);
  const favorite = prefs.favorites.includes(key);
  const hidden = prefs.hidden.includes(key);
  const toggle = (list:'favorites'|'hidden') => {
    const has = prefs[list].includes(key);
    onPrefs({...prefs, [list]:has ? prefs[list].filter(x=>x !== key) : [...prefs[list],key]});
  };
  const Icon = place.type === 'cafe' ? Coffee : UtensilsCrossed;
  return <li className="food-place" data-halal={place.halal} data-hidden={hidden}>
    <div className="food-place-head">
      <Icon size={18} aria-hidden="true"/>
      <strong>{place.name}</strong>
      <span className="food-halal" data-level={place.halal} title={place.halal_note ?? undefined}>{halalLabels[place.halal]}</span>
      {place.verified === 'confirmed' && <span className="food-verified"><BadgeCheck size={14} aria-hidden="true"/> تأكدت منه</span>}
      {place.verified === 'contacted' && <span className="food-verified" data-pending="true"><Clock3 size={14} aria-hidden="true"/> تواصلت وننتظر الرد</span>}
    </div>
    <span className="food-meta">
      {place.cuisine && <span>{place.cuisine}</span>}
      {place.rating ? <span><Star size={13} aria-hidden="true"/> {place.rating.toFixed(1)}{place.reviews ? ' (' + cardNumber(place.reviews) + ')' : ''}</span> : null}
      {place.meal && <span>{mealLabels[place.meal]}</span>}
      {place.price_pp_sar ? <span>حوالي {cardNumber(Math.round(place.price_pp_sar))} ريال للشخص{place.price_pp_local && place.currency && place.currency !== 'SAR' ?
        ' (' + cardNumber(Math.round(place.price_pp_local)) + ' ' + place.currency + ')' : ''}</span> : price(place.price) && <span dir="ltr">{price(place.price)}</span>}
      {place.area && <span>{place.area}</span>}
    </span>
    {place.halal_note && <small className="food-halal-note">{place.halal_note}</small>}
    {(place.pros?.length || place.cons?.length) ? <div className="food-opinions">
      {place.pros?.length ? <ul aria-label="إيجابيات من المراجعات">{place.pros.slice(0,3).map(text=><li key={text}><ThumbsUp size={13} aria-hidden="true"/> {text}</li>)}</ul> : null}
      {place.cons?.length ? <ul aria-label="سلبيات من المراجعات">{place.cons.slice(0,3).map(text=><li key={text}><ThumbsDown size={13} aria-hidden="true"/> {text}</li>)}</ul> : null}
    </div> : null}
    {place.must_try && <small>جرّب: <b>{place.must_try}</b></small>}
    <span className="food-actions">
      <a href={mapsLink(place,city)} target="_blank" rel="noreferrer"><MapPin size={14} aria-hidden="true"/> الخريطة</a>
      {place.phone && <a href={'tel:' + place.phone.replace(/[^+\d]/g,'')} dir="ltr"><Phone size={14} aria-hidden="true"/> {place.phone}</a>}
      {place.website && /^https?:\/\//.test(place.website) && <a href={place.website} target="_blank" rel="noreferrer"><Globe size={14} aria-hidden="true"/> الموقع</a>}
      <button type="button" className="secondary" aria-pressed={favorite} onClick={()=>toggle('favorites')}><Heart size={14} aria-hidden="true"/> {favorite ? 'مفضل' : 'أضف للمفضلة'}</button>
      <button type="button" className="secondary" aria-pressed={hidden} onClick={()=>toggle('hidden')}><EyeOff size={14} aria-hidden="true"/> {hidden ? 'أظهره' : 'أخفِه'}</button>
      {onAdd && days && days.length > 0 && <AddToDayButton days={days} onAdd={onAdd} item={{
        slot:place.meal ? mealSlot[place.meal] : place.type === 'cafe' ? 'morning' : 'evening', kind:'place', name:place.name,
        price:place.price_pp_sar ? Math.round(place.price_pp_sar) : null, walk:null,
        maps:mapsLink(place,city)}}/>}
    </span>
  </li>;
}

function FoodFilters({prefs, onPrefs, showHidden, onShowHidden}: {prefs:FoodPrefs; onPrefs:(p:FoodPrefs)=>void; showHidden:boolean; onShowHidden:(v:boolean)=>void}) {
  return <div className="food-filters">
    <label>الحلال
      <select value={prefs.minHalal} onChange={event=>onPrefs({...prefs, minHalal:event.target.value as HalalLevel})}>
        <option value="certified">بشهادة بس</option>
        <option value="muslim_owned">حلال بالكامل (شهادة أو ملاك مسلمين)</option>
        <option value="halal_options">يشمل اللي فيه خيارات حلال</option>
        <option value="needs_check">يشمل اللي يحتاج تتأكد</option>
        <option value="unverified">الكل</option>
      </select>
    </label>
    <label className="food-show-hidden"><input type="checkbox" checked={showHidden} onChange={event=>onShowHidden(event.target.checked)}/> اعرض المخفي</label>
  </div>;
}

/** مطاعم ومقاهي مدينة وحدة. */
export function CityFood({country, city, days, onAdd, data}: {country:string; city:string; days?:readonly TripDay[]; onAdd?:AddToDay; data?:FoodCity|null}) {
  const entry = data === undefined ? cityFood(country,city) : data;
  const [prefs,onPrefs] = useFoodPrefs();
  const [showHidden,setShowHidden] = useState(false);
  const [meal,setMeal] = useState<Meal|null>(null);
  if (!entry) return null;
  const meals = (Object.keys(mealLabels) as Meal[]).filter(item=>entry.places.some(place=>place.meal === item));
  const all = visiblePlaces(entry.ar,entry.places,prefs,showHidden);
  const places = meal ? all.filter(place=>place.meal === meal) : all;
  const estimate = dailyFoodEstimate(all);
  const hiddenByHalal = entry.places.filter(place=>halalRank[place.halal] > halalRank[prefs.minHalal]).length;
  const cityDays = days?.filter(day=>day.city === city || day.city === entry.ar);
  return <section className="food-guide" aria-label={'أكل حلال في ' + entry.ar}>
    <h3><UtensilsCrossed size={20} aria-hidden="true"/> مطاعم ومقاهي حلال في {cityWithCountry(entry.ar,country)}</h3>
    <FoodFilters prefs={prefs} onPrefs={onPrefs} showHidden={showHidden} onShowHidden={setShowHidden}/>
    {meals.length > 0 && <div className="food-meals" role="group" aria-label="الوجبة">
      <button type="button" className="secondary" aria-pressed={meal === null} onClick={()=>setMeal(null)}>الكل</button>
      {meals.map(item=><button key={item} type="button" className="secondary" aria-pressed={meal === item} onClick={()=>setMeal(item)}>{mealLabels[item]}</button>)}
    </div>}
    {estimate && <p className="food-estimate">أكلك باليوم تقريبًا: <b>{cardNumber(Math.round(estimate.total))} ريال</b> للشخص
      {' '}({[estimate.breakfast && 'فطور ' + cardNumber(Math.round(estimate.breakfast)), estimate.lunch && 'غداء ' + cardNumber(Math.round(estimate.lunch)),
        estimate.dinner && 'عشاء ' + cardNumber(Math.round(estimate.dinner))].filter(Boolean).join(' + ')}){estimate.complete ? '' : '، وناقص وجبة ما لها سعر'}</p>}
    {places.length ? <ul className="food-list">{places.map(place=><PlaceCard key={place.name} city={entry.ar} place={place} prefs={prefs} onPrefs={onPrefs} days={cityDays} onAdd={onAdd}/>)}</ul> :
      <p className="ready-muted">ما فيه أماكن بهالفلتر.</p>}
    <small className="ready-muted">
      {hiddenByHalal > 0 ? cardNumber(hiddenByHalal) + ' أماكن مخفية حسب فلتر الحلال. ' : ''}
      الأسعار تقريبية، والتقييمات والآراء ملخّصة بـ Gemini من مراجعات Google Maps{entry.checked ? '، آخر تحديث ' + dateText(entry.checked) : ''}. تأكد من الحلال من المطعم نفسه قبل الطلب.
    </small>
  </section>;
}

/** في صفحة الدولة: المدن مع سبب الزيارة والمدة، ومطاعم كل مدينة. */
export function CountryFood({code}: {code:string}) {
  const entry = countryFood(code);
  const [open,setOpen] = useState(0);
  if (!entry || !entry.cities.length) return <section className="panel food-guide"><h2>المدن والأكل الحلال</h2>
    <p className="ready-muted">ما وصلتنا مدن ومطاعم لهالدولة للحين.</p></section>;
  const city = entry.cities[Math.min(open,entry.cities.length - 1)];
  return <section className="panel food-guide" aria-label="المدن والأكل الحلال">
    <h2>المدن والأكل الحلال</h2>
    <div className="food-cities" role="tablist" aria-label="المدن">
      {entry.cities.map((item,index)=><button key={item.en} type="button" role="tab" aria-selected={index === open} onClick={()=>setOpen(index)}>
        <b>{item.ar}</b>{item.days ? <small>{cardNumber(item.days)} أيام</small> : null}</button>)}
    </div>
    {city.why && <p>{city.why}</p>}
    <CityFood country={code} city={city.ar} data={city}/>
  </section>;
}
