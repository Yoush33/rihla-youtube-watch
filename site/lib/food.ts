import data from './food.json';

export type HalalLevel = 'certified'|'muslim_owned'|'halal_options'|'unverified';
export const halalLabels:Record<HalalLevel,string> = {
  certified:'حلال بشهادة', muslim_owned:'حلال بالكامل (ملاك مسلمين)', halal_options:'فيه خيارات حلال', unverified:'الحلال غير مؤكد',
};
export const halalRank:Record<HalalLevel,number> = {certified:0, muslim_owned:1, halal_options:2, unverified:3};

export type FoodPlace = {
  name:string; type:'restaurant'|'cafe'; cuisine?:string|null;
  rating?:number|null; reviews?:number|null; price?:number|null;
  area?:string|null; lat?:number|null; lng?:number|null; maps_url?:string|null;
  halal:HalalLevel; halal_note?:string|null;
  pros?:string[]; cons?:string[]; must_try?:string|null;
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
