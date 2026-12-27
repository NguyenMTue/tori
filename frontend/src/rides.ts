import type { Locale } from "./api";
// Made by map/rides.mjs from the streets of the city tiles.
import lines from "./rides.json";
import { distance, type Point, type Road } from "./trip-road";

// Easy riding in the city, stops not counted.
const paces = { city: 15, road: 20 };

// The lines follow the one-way streets of the map data, which can be out of date.
export const warning = {
  vi: "Đây chỉ là gợi ý. Đường một chiều lấy theo bản đồ tháng 12/2026 và có thể đã đổi: luôn theo biển báo, luật giao thông và tình hình trên đường.",
  en: "These are only suggestions. One-way streets follow the map of December 2026 and may have changed: signs, road rules and the traffic come first.",
};

/** Sample rides that start and end at the Ho Chi Minh City store. */
export const rides = [
  {
    id: "landmarks", pace: paces.city,
    name: { vi: "Vòng quanh trung tâm Sài Gòn", en: "Around central Saigon" },
    via: { vi: "Lê Lợi, Tôn Đức Thắng, Lê Duẩn, Hồ Con Rùa, Nhà thờ Đức Bà", en: "Lê Lợi, Tôn Đức Thắng, Lê Duẩn, Turtle Lake, Notre-Dame Cathedral" },
    surface: { vi: "Phố trong trung tâm, đường nhựa, nhiều ngã tư và đèn đỏ", en: "Paved city-centre streets with many junctions and lights" },
    bike: { vi: "Xe đạp đường phố, xe gấp", en: "City or folding bike" },
  },
  {
    id: "thu-thiem", pace: paces.city,
    name: { vi: "Qua cầu Ba Son sang Thủ Thiêm", en: "Over Ba Son Bridge to Thủ Thiêm" },
    via: { vi: "Cầu Ba Son, Nguyễn Thiện Thành, Mai Chí Thọ, cầu Thủ Thiêm, Lê Duẩn, Nguyễn Du", en: "Ba Son Bridge, Nguyễn Thiện Thành, Mai Chí Thọ, Thủ Thiêm Bridge, Lê Duẩn, Nguyễn Du" },
    surface: { vi: "Đại lộ rộng và đường ven sông, có hai cầu dốc", en: "Wide avenues and riverside roads, with two climbs over bridges" },
    bike: { vi: "Xe đạp đường phố hoặc xe touring", en: "City or touring bike" },
  },
  {
    id: "phu-my-hung", pace: paces.road,
    name: { vi: "Xuống Phú Mỹ Hưng", en: "Down to Phú Mỹ Hưng" },
    via: { vi: "Cầu Khánh Hội, Huỳnh Tấn Phát, Nguyễn Lương Bằng, Nguyễn Thị Thập, Nguyễn Hữu Thọ, cầu Kênh Tẻ", en: "Khánh Hội Bridge, Huỳnh Tấn Phát, Nguyễn Lương Bằng, Nguyễn Thị Thập, Nguyễn Hữu Thọ, Kênh Tẻ Bridge" },
    surface: { vi: "Đường lớn đông xe tải và xe máy, xen các phố yên trong khu dân cư; nên đi sớm", en: "Busy main roads with trucks and motorbikes, and quieter residential streets; go early" },
    bike: { vi: "Xe đạp đua hoặc xe touring", en: "Road or touring bike" },
  },
] satisfies { id: keyof typeof lines; pace: number; name: Record<Locale, string>; via: Record<Locale, string>; surface: Record<Locale, string>; bike: Record<Locale, string> }[];

export type Ride = (typeof rides)[number];

/** What the map draws. The box is the one of the city's tiles. */
export const rideRoad = (ride: Ride): Road => ({ store: "hcmc", bounds: [106.52, 10.62, 106.9, 10.96], line: lines[ride.id] as Point[] });

export const kilometres = (ride: Ride) => (lines[ride.id] as Point[]).reduce((sum, point, index, line) => index ? sum + distance(line[index - 1], point) : 0, 0) / 1000;

/** Riding time, to the nearest five minutes. */
export const minutes = (ride: Ride) => Math.round(kilometres(ride) / ride.pace * 12) * 5;

const xml = (text: string) => text.replace(/[&<>"]/g, (sign) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[sign]!);

export function gpx(ride: Ride, locale: Locale) {
  const name = xml(ride.name[locale]);
  return `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Tori" xmlns="http://www.topografix.com/GPX/1/1">
<metadata><name>${name}</name><desc>${xml(warning[locale])}</desc><copyright author="OpenStreetMap contributors"><license>https://opendatacommons.org/licenses/odbl/1-0/</license></copyright></metadata>
<trk><name>${name}</name><trkseg>
${rideRoad(ride).line.map(([lng, lat]) => `<trkpt lat="${lat}" lon="${lng}"/>`).join("\n")}
</trkseg></trk>
</gpx>
`;
}
