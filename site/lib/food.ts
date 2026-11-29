import data from './food.json';

export type HalalLevel = 'certified'|'muslim_owned'|'halal_options'|'needs_check'|'unverified';
export const halalLabels:Record<HalalLevel,string> = {
  certified:'حلال بشهادة', muslim_owned:'حلال بالكامل (ملاك مسلمين)', halal_options:'فيه خيارات حلال', needs_check:'يحتاج تتأكد', unverified:'الحلال غير مؤكد',
};
export const halalRank:Record<HalalLevel,number> = {certified:0, muslim_owned:1, halal_options:2, needs_check:3, unverified:4};
export type Meal = 'breakfast'|'lunch'|'dinner';
export const mealLabels:Record<Meal,string> = {breakfast:'فطور', lunch:'غداء', dinner:'عشاء'};
export const mealSlot:Record<Meal,'morning'|'noon'|'evening'> = {breakfast:'morning', lunch:'noon', dinner:'evening'};

export type FoodPlace = {
  name:string; type:'restaurant'|'cafe'; cuisine?:string|null;
  rating?:number|null; reviews?:number|null; price?:number|null;
  area?:string|null; lat?:number|null; lng?:number|null; maps_url?:string|null;
  halal:HalalLevel; halal_note?:string|null;
  pros?:string[]; cons?:string[]; must_try?:string|null;
  meal?:Meal|null; price_pp_sar?:number|null; price_pp_local?:number|null; currency?:string|null;
  phone?:string|null; website?:string|null;
  /** confirmed = يوسف تأكد بنفسه، contacted = تواصل وينتظر رد */
  verified?:'confirmed'|'contacted'|null;
};
export type FoodCity = {ar:string; en:string; lat?:number|null; lng?:number|null; why?:string|null; days?:number|null;
  places:FoodPlace[]; checked?:string|null; source?:string|null};
export type FoodCountry = {name?:string; cities:FoodCity[]; checked?:string|null};
type FoodFile = {updated:string|null; countries:Record<string,FoodCountry>};
const file = data as unknown as FoodFile;

const levels = Object.keys(halalLabels) as HalalLevel[];
const cleanLevel = (value:unknown):HalalLevel => levels.includes(value as HalalLevel) ? value as HalalLevel : 'unverified';

export function countryFood(iso:string):FoodCountry|null {
  const entry = file.countries[iso.toUpperCase()];
  if (!entry) return null;
  return {...entry, cities:entry.cities.map(city=>({...city, places:(city.places ?? []).map(place=>({...place, halal:cleanLevel(place.halal)}))}))};
}

export function cityFood(iso:string, city:string):FoodCity|null {
  const entry = countryFood(iso);
  if (!entry) return null;
  const key = city.trim().toLowerCase();
  return entry.cities.find(item=>item.ar === city || item.en.toLowerCase() === key) ?? null;
}

export const placeKey = (city:string, place:FoodPlace) => city + '|' + place.name;
export const mapsLink = (place:FoodPlace, city:string) => place.maps_url && /^https?:\/\//.test(place.maps_url) ? place.maps_url :
  'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(place.name + ' ' + city);

// تفضيلات المستخدم: أقل مستوى حلال يقبله، والمخفي والمفضل. تنحفظ على الجهاز.
export type FoodPrefs = {minHalal:HalalLevel; hidden:string[]; favorites:string[]};
const prefsKey = 'rihla-food';
export const foodPrefsEvent = prefsKey;
export function readFoodPrefs():FoodPrefs {
  try {
    const raw = JSON.parse(globalThis.localStorage?.getItem(prefsKey) ?? 'null') as Partial<FoodPrefs>|null;
    return {minHalal:cleanLevel(raw?.minHalal ?? 'muslim_owned'),
      hidden:Array.isArray(raw?.hidden) ? raw.hidden.filter(x=>typeof x === 'string').slice(0,2000) : [],
      favorites:Array.isArray(raw?.favorites) ? raw.favorites.filter(x=>typeof x === 'string').slice(0,2000) : []};
  } catch {
    return {minHalal:'muslim_owned', hidden:[], favorites:[]};
  }
}
export function writeFoodPrefs(prefs:FoodPrefs) {
  try {
    globalThis.localStorage?.setItem(prefsKey,JSON.stringify(prefs));
    globalThis.dispatchEvent?.(new Event(prefsKey));
  } catch { /* التخزين المحلي غير متاح */ }
}

/** يفلتر ويرتب: المفضل أول، ثم الأوثق حلالًا، ثم الأعلى تقييمًا. */
export function visiblePlaces(city:string, places:readonly FoodPlace[], prefs:FoodPrefs, showHidden = false) {
  return places
    .filter(place=>halalRank[place.halal] <= halalRank[prefs.minHalal] || prefs.favorites.includes(placeKey(city,place)))
    .filter(place=>showHidden || !prefs.hidden.includes(placeKey(city,place)))
    .sort((a,b)=>Number(prefs.favorites.includes(placeKey(city,b))) - Number(prefs.favorites.includes(placeKey(city,a))) ||
      halalRank[a.halal] - halalRank[b.halal] || (b.rating ?? 0) - (a.rating ?? 0));
}

const median = (values:number[]) => {
  if (!values.length) return null;
  const sorted = [...values].sort((a,b)=>a-b);
  return sorted[Math.floor((sorted.length - 1) / 2)];
};

/** تقدير أكل يوم كامل للشخص: الوسيط لكل وجبة (فطور + غداء + عشاء). */
export function dailyFoodEstimate(places:readonly FoodPlace[]) {
  const parts = (Object.keys(mealLabels) as Meal[]).map(meal=>median(places
    .filter(place=>place.meal === meal && typeof place.price_pp_sar === 'number' && place.price_pp_sar > 0)
    .map(place=>place.price_pp_sar as number)));
  if (parts.every(part=>part === null)) return null;
  return {total:parts.reduce<number>((sum,part)=>sum + (part ?? 0),0), complete:parts.every(part=>part !== null),
    breakfast:parts[0], lunch:parts[1], dinner:parts[2]};
}
