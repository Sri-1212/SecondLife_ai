import { ApiError } from '../errors';
import type {
  BuyRequestPayload,
  MarketItem,
  MarketQueryParams,
  MarketResponse,
  Offer,
} from '../types';

const nowMs = Date.now();

const MOCK_MARKET_ITEMS: MarketItem[] = [
  {
    id: 'mkt-1',
    title: 'Solid Pine Wooden Crate',
    description: 'Sturdy vintage pine crate, great for bookshelves or balcony planters.',
    category: 'wood',
    condition_label: 'fair',
    city: 'Bengaluru',
    price_expected_inr: 220,
    seller_first_name: 'Aarav',
    created_at: new Date(nowMs - 25 * 60 * 1000).toISOString(),
    image_url: '/samples/wooden-box.jpg',
    fair_band: [250, 450],
    fair_price_label: 'good_deal',
  },
  {
    id: 'mkt-2',
    title: 'Set of 4 Mason Glass Jars',
    description: 'Clean airtight jars ideal for pantry storage or DIY terrariums.',
    category: 'glassware',
    condition_label: 'good',
    city: 'Bengaluru',
    price_expected_inr: 180,
    seller_first_name: 'Meera',
    created_at: new Date(nowMs - 2 * 60 * 60 * 1000).toISOString(),
    image_url: '/samples/glass-jar.jpg',
    fair_band: [120, 220],
    fair_price_label: 'fair',
  },
  {
    id: 'mkt-3',
    title: 'Clear PET Storage Bottles (Pack of 6)',
    description: 'Washed 1L bottles ready for garden drip irrigation or craft projects.',
    category: 'plastic',
    condition_label: 'good',
    city: 'Mysuru',
    price_expected_inr: 90,
    seller_first_name: 'Rohan',
    created_at: new Date(nowMs - 5 * 60 * 60 * 1000).toISOString(),
    image_url: '/samples/plastic-bottle.jpg',
    fair_band: [40, 80],
    fair_price_label: 'high',
  },
  {
    id: 'mkt-4',
    title: 'Teakwood Study Side Table',
    description: 'Compact wooden side table with minor surface scratches, solid joints.',
    category: 'furniture',
    condition_label: 'fair',
    city: 'Bengaluru',
    price_expected_inr: 750,
    seller_first_name: 'Divya',
    created_at: new Date(nowMs - 1 * 24 * 60 * 60 * 1000).toISOString(),
    image_url: '/samples/wooden-box.jpg',
    fair_band: [800, 1400],
    fair_price_label: 'good_deal',
  },
  {
    id: 'mkt-5',
    title: 'Stainless Steel Kettle',
    description: '1.5L stovetop kettle, clean interior, handle slightly loose.',
    category: 'metal',
    condition_label: 'poor',
    city: 'Chennai',
    price_expected_inr: 260,
    seller_first_name: 'Karthik',
    created_at: new Date(nowMs - 2 * 24 * 60 * 60 * 1000).toISOString(),
    image_url: '/samples/glass-jar.jpg',
    fair_band: [180, 320],
    fair_price_label: 'fair',
  },
  {
    id: 'mkt-6',
    title: 'Handwoven Cotton Table Runner',
    description: 'Gently used indigo cotton runner, freshly laundered.',
    category: 'textile',
    condition_label: 'good',
    city: 'Bengaluru',
    price_expected_inr: 320,
    seller_first_name: 'Sneha',
    created_at: new Date(nowMs - 3 * 24 * 60 * 60 * 1000).toISOString(),
    image_url: '/samples/plastic-bottle.jpg',
    fair_band: [200, 350],
    fair_price_label: 'fair',
  },
];

const requestedIds = new Set<string>();
const reportCounts = new Map<string, number>();

/** Return filtered, sorted, paginated mock Marketplace items. */
export async function mockGetMarket(params: MarketQueryParams = {}): Promise<MarketResponse> {
  const q = (params.query || '').trim().toLowerCase();
  const cat = (params.category || '').trim().toLowerCase();
  const city = (params.city || '').trim().toLowerCase();
  const cond = (params.condition || '').trim().toLowerCase();
  const maxPrice = params.max_price;

  let filtered = MOCK_MARKET_ITEMS.filter((item) => {
    if ((reportCounts.get(item.id) || 0) >= 3) {
      return false;
    }
    if (cat && item.category.toLowerCase() !== cat) {
      return false;
    }
    if (city && !item.city.toLowerCase().includes(city)) {
      return false;
    }
    if (cond && item.condition_label.toLowerCase() !== cond) {
      return false;
    }
    if (maxPrice !== undefined && maxPrice !== null) {
      if (item.price_expected_inr === null || item.price_expected_inr > maxPrice) {
        return false;
      }
    }
    if (q) {
      const hay = `${item.title} ${item.description} ${item.category}`.toLowerCase();
      if (!hay.includes(q)) {
        return false;
      }
    }
    return true;
  }).map((item) => ({
    ...item,
    already_requested: requestedIds.has(item.id),
  }));

  if (params.sort === 'price_asc') {
    filtered = [...filtered].sort(
      (a, b) => (a.price_expected_inr ?? Infinity) - (b.price_expected_inr ?? Infinity),
    );
  } else if (params.sort === 'price_desc') {
    filtered = [...filtered].sort(
      (a, b) => (b.price_expected_inr ?? -Infinity) - (a.price_expected_inr ?? -Infinity),
    );
  }

  const offset = params.offset ?? 0;
  const limit = Math.min(params.limit ?? 20, 50);
  return {
    items: filtered.slice(offset, offset + limit),
    total: filtered.length,
  };
}

/** Return a single mock Marketplace item by ID. */
export async function mockGetMarketItem(id: string): Promise<MarketItem> {
  const found = MOCK_MARKET_ITEMS.find(
    (item) => item.id === id && (reportCounts.get(item.id) || 0) < 3,
  );
  if (!found) {
    throw new ApiError('Listing not found.', 'not_found', 404);
  }
  return { ...found, already_requested: requestedIds.has(found.id) };
}

/** Return mock new item count since a timestamp. */
export async function mockGetNewCount(since: string): Promise<{ count: number }> {
  const sinceMs = Date.parse(since);
  if (Number.isNaN(sinceMs)) {
    return { count: 0 };
  }
  const count = MOCK_MARKET_ITEMS.filter(
    (item) => (reportCounts.get(item.id) || 0) < 3 && Date.parse(item.created_at) > sinceMs,
  ).length;
  return { count };
}

/** Submit a mock citizen buy request on a Marketplace listing. */
export async function mockRequestToBuy(
  id: string,
  payload: BuyRequestPayload,
  token: string | null,
): Promise<Offer> {
  if (!token) {
    throw new ApiError('Please log in to send a buy request.', 'unauthorized', 401);
  }
  if (requestedIds.has(id)) {
    throw new ApiError('You have already sent a buy request for this listing.', 'conflict', 409);
  }
  const item = await mockGetMarketItem(id);
  requestedIds.add(id);
  return {
    id: `mock-req-${Date.now()}`,
    listing_id: item.id,
    listing_title: item.title,
    listing_path: 'sell',
    city: item.city,
    partner_id: '',
    message: payload.message,
    offer_price_inr: payload.offer_price_inr ?? null,
    contact_note: payload.contact_note,
    status: 'pending',
    created_at: new Date().toISOString(),
  };
}

/** Submit a mock report on a Marketplace listing. */
export async function mockReportListing(
  id: string,
  _reason: string,
  token: string | null,
): Promise<{ status: string; hidden: boolean }> {
  if (!token) {
    throw new ApiError('Please log in to report a listing.', 'unauthorized', 401);
  }
  const next = (reportCounts.get(id) || 0) + 1;
  reportCounts.set(id, next);
  return { status: 'reported', hidden: next >= 3 };
}
