import cityNames from './city-names-en.json';
import data from './tours.json';

export type Tour = {
  code:string; title:string; url:string; image:string|null;
  price_sar:number|null; minutes:number|null; rating:number|null; reviews:number;
  free_cancel:boolean;
};
type ToursFile = {updated:string|null; source:string; cities:Record<string,{destination:string; tours:Tour[]}>};
const file = data as unknown as ToursFile;

export const toursUpdated = file.updated;
export const cityNameEn = (city:string) => (cityNames as Record<string,string>)[city] ?? null;

/** الرحلات المسحوبة من Viator لمدينة، مفتاحها "رمز الدولة:اسم المدينة بالعربي". */
export function cityTours(country:string, city:string):Tour[] {
  return file.cities[country.toUpperCase() + ':' + city]?.tours ?? [];
}

/** روابط بحث جاهزة في مواقع حجز الرحلات، تشتغل حتى لو ما فيه بيانات مسحوبة. */
export function tourSearchLinks(city:string) {
  const name = cityNameEn(city) ?? city;
  const q = encodeURIComponent(name);
  return [
    {label:'Viator', url:'https://www.viator.com/searchResults/all?text=' + q},
    {label:'GetYourGuide', url:'https://www.getyourguide.com/s/?q=' + q},
    {label:'Klook', url:'https://www.klook.com/search/result/?query=' + q},
  ];
}
