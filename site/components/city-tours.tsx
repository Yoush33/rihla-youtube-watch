'use client';

import {ExternalLink, Star, Ticket} from 'lucide-react';
import '../app/day-strip.css';
import {formatArabicDuration} from '../lib/arabic-duration';
import {cityWithCountry} from '../lib/place-label';
import {cityTours, tourSearchLinks, toursUpdated} from '../lib/tours';
import {cardMoney, cardNumber, dateText} from '../lib/trip-card';
import type {TripDay} from '../lib/trip-days';
import {AddToDayButton, type AddToDay} from './day-strip';

/** رحلات ونشاطات المدينة بأسعارها وروابط الحجز. */
export function CityTours({city, country, days, onAdd}: {city:string; country:string; days?:readonly TripDay[]; onAdd?:AddToDay}) {
  const tours = cityTours(country,city);
  const links = tourSearchLinks(city);
  const cityDays = days?.filter(day=>day.city === city) ?? [];
  return <section className="city-tours" aria-label={'رحلات ونشاطات في ' + city}>
    <h3><Ticket size={20} aria-hidden="true"/> رحلات ونشاطات في {cityWithCountry(city,country)}</h3>
    {tours.length > 0 ? <ul>
      {tours.map(tour=><li key={tour.code}>
        {tour.image && <img src={tour.image} alt="" loading="lazy"/>}
        <div className="city-tour-body">
          <strong>{tour.title}</strong>
          <span className="city-tour-meta">
            {tour.price_sar !== null ? <b>يبدأ من {cardMoney(tour.price_sar)}</b> : <span>السعر في صفحة الحجز</span>}
            {tour.minutes !== null && <span>{formatArabicDuration(tour.minutes)}</span>}
            {tour.rating !== null && <span><Star size={14} aria-hidden="true"/> {tour.rating.toFixed(1)} ({cardNumber(tour.reviews)} تقييم)</span>}
            {tour.free_cancel && <span className="city-tour-free">إلغاء مجاني</span>}
          </span>
          <span className="city-tour-actions">
            <a className="city-tour-book" href={tour.url} target="_blank" rel="noreferrer sponsored">احجز <ExternalLink size={14} aria-hidden="true"/></a>
            {onAdd && cityDays.length > 0 && <AddToDayButton days={cityDays} onAdd={onAdd}
              item={{slot:'noon', kind:'event', name:tour.title.slice(0,300), price:tour.price_sar, walk:null, maps:tour.url}}/>}
          </span>
        </div>
      </li>)}
    </ul> : <p className="ready-muted">ما عندنا رحلات مسحوبة لهالمدينة للحين. ابحث مباشرة:</p>}
    <p className="city-tour-links">
      {tours.length > 0 && <span>المزيد في: </span>}
      {links.map(link=><a key={link.label} href={link.url} target="_blank" rel="noreferrer">{link.label}</a>)}
    </p>
    {tours.length > 0 && <small className="ready-muted">الأسعار "تبدأ من" وتتغير حسب التاريخ وعدد الأشخاص. المصدر Viator{toursUpdated ? '، آخر تحديث ' + dateText(toursUpdated.slice(0,10)) : ''}.</small>}
  </section>;
}
