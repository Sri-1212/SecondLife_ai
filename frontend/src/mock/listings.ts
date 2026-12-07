import { ApiError } from '../errors';
import { mockMe } from './auth';
import type {
  CreateListingPayload,
  CreateOfferPayload,
  ImpactSummary,
  Listing,
  ListingPath,
  Offer,
  OrgType,
  User,
} from '../types';

const ORG_TYPE_TO_PATH: Record<OrgType, ListingPath> = {
  ngo: 'donate',
  recycler: 'recycle',
  buyer: 'sell',
};

let mockListings: Listing[] = [
  {
    id: 'listing-demo-1',
    user_id: 'user-citizen-demo',
    item_id: 'item-demo-1',
    path: 'donate',
    title: 'Pine wood storage crate for classroom books',
    description: 'Clean, sturdy wooden crate with minor surface scratches.',
    category: 'wooden_crate',
    condition_label: 'good',
    city: 'Bengaluru',
    price_expected_inr: null,
    status: 'open',
    claimed_offer_id: null,
    offers_count: 1,
    created_at: '2026-12-03T11:30:00Z',
  },
  {
    id: 'listing-demo-2',
    user_id: 'user-other-citizen',
    item_id: 'item-demo-2',
    path: 'recycle',
    title: 'Bundle of 6 clear PET bottles',
    description: 'Rinsed and flattened clear plastic bottles ready for dry-waste pickup.',
    category: 'plastic_bottle',
    condition_label: 'fair',
    city: 'Bengaluru',
    price_expected_inr: 25,
    status: 'open',
    claimed_offer_id: null,
    offers_count: 0,
    created_at: '2026-12-04T15:10:00Z',
  },
  {
    id: 'listing-demo-3',
    user_id: 'user-other-citizen',
    item_id: 'item-demo-3',
    path: 'sell',
    title: 'Solid teak study side table (minor scratch)',
    description: 'Sturdy wooden side table suitable for polishing or resale.',
    category: 'wooden_furniture',
    condition_label: 'good',
    city: 'Bengaluru',
    price_expected_inr: 450,
    status: 'open',
    claimed_offer_id: null,
    offers_count: 0,
    created_at: '2026-12-05T09:00:00Z',
  },
];

let mockOffers: Offer[] = [
  {
    id: 'offer-demo-1',
    listing_id: 'listing-demo-1',
    partner_id: 'user-partner-pending-demo',
    partner_name: 'Meera Demo',
    org_name: 'DEMO Sahaya Community Trust',
    org_type: 'ngo',
    message: 'We can pick this up this weekend for our community reading corner.',
    offer_price_inr: null,
    contact_note: 'Demo pickup desk: +91-00000-11111 (Sat 10 AM–1 PM)',
    status: 'pending',
    created_at: '2026-12-04T09:15:00Z',
  },
];

async function requireMockUser(token: string | null): Promise<User> {
  return mockMe(token);
}

export async function mockCreateListing(
  payload: CreateListingPayload,
  token: string | null,
): Promise<Listing> {
  const user = await requireMockUser(token);
  if (user.role !== 'citizen' && user.role !== 'admin') {
    throw new ApiError('Only citizens can publish listings.', 'forbidden', 403);
  }

  const itemKey = payload.item_id.toLowerCase();
  if ((itemKey.includes('block') || itemKey.includes('hazard')) && payload.path !== 'recycle') {
    throw new ApiError(
      'Hazardous items cannot be donated or sold. Only safe recycling is allowed.',
      'bad_request',
      400,
    );
  }

  const category = itemKey.includes('glass')
    ? 'glassware'
    : itemKey.includes('plastic') || itemKey.includes('bottle')
      ? 'plastic'
      : itemKey.includes('block') || itemKey.includes('hazard')
        ? 'electronics'
        : 'wood';

  const condition_label = itemKey.includes('block') || itemKey.includes('hazard') ? 'poor' : 'good';

  const cleanCity = (payload.city || '').trim();
  if (!cleanCity) {
    throw new ApiError('Please enter your city.', 'bad_request', 422);
  }
  if (!payload.title.trim()) {
    throw new ApiError('Please enter a listing title.', 'bad_request', 422);
  }

  const created: Listing = {
    id: `listing-${Date.now()}`,
    user_id: user.id,
    item_id: payload.item_id,
    path: payload.path,
    title: payload.title.trim(),
    description: payload.description.trim(),
    category,
    condition_label,
    city: cleanCity,
    price_expected_inr: payload.path === 'sell' ? (payload.price_expected_inr ?? null) : null,
    status: 'open',
    claimed_offer_id: null,
    offers_count: 0,
    created_at: new Date().toISOString(),
  };
  mockListings = [created, ...mockListings];
  return created;
}

export async function mockMyListings(token: string | null): Promise<Listing[]> {
  const user = await requireMockUser(token);
  return mockListings.filter((listing) => listing.user_id === user.id);
}

export async function mockPartnerListings(
  city?: string,
  token?: string | null,
): Promise<Listing[]> {
  const user = await requireMockUser(token ?? null);
  if (user.role !== 'partner') {
    throw new ApiError('Partner account required.', 'forbidden', 403);
  }
  if (!user.verified) {
    throw new ApiError(
      'Your organisation is waiting for verification by the SecondLife team.',
      'forbidden',
      403,
    );
  }

  const allowedPath = user.org_type ? ORG_TYPE_TO_PATH[user.org_type] : undefined;
  const targetCity = (city?.trim() || user.city || '').toLowerCase();

  return mockListings
    .filter((listing) => {
      if (listing.status !== 'open') return false;
      if (allowedPath && listing.path !== allowedPath) return false;
      if (targetCity && listing.city.toLowerCase() !== targetCity) return false;
      return true;
    })
    .map(({ user_id: _omit, ...rest }) => rest);
}

export async function mockGetListing(
  listingId: string,
  token?: string | null,
): Promise<Listing> {
  const user = await requireMockUser(token ?? null);
  const found = mockListings.find((listing) => listing.id === listingId);
  if (!found) {
    throw new ApiError('Listing not found.', 'not_found', 404);
  }
  if (found.user_id === user.id) {
    return found;
  }
  if (user.role === 'partner' && user.verified) {
    const allowedPath = user.org_type ? ORG_TYPE_TO_PATH[user.org_type] : undefined;
    if (
      (!allowedPath || found.path === allowedPath) &&
      found.city.toLowerCase() === user.city.toLowerCase()
    ) {
      const { user_id: _omit, ...anonymized } = found;
      return anonymized;
    }
  }
  throw new ApiError('You do not have permission to view this listing.', 'forbidden', 403);
}

export async function mockCreateOffer(
  listingId: string,
  payload: CreateOfferPayload,
  token: string | null,
): Promise<Offer> {
  const user = await requireMockUser(token);
  if (user.role !== 'partner') {
    throw new ApiError('Only partner accounts can send offers.', 'forbidden', 403);
  }
  if (!user.verified) {
    throw new ApiError('Only verified partners can send offers.', 'forbidden', 403);
  }

  const listing = mockListings.find((l) => l.id === listingId);
  if (!listing) {
    throw new ApiError('Listing not found.', 'not_found', 404);
  }
  if (listing.status !== 'open') {
    throw new ApiError('This listing is no longer open for offers.', 'conflict', 409);
  }

  const duplicate = mockOffers.find(
    (o) => o.listing_id === listingId && o.partner_id === user.id && o.status === 'pending',
  );
  if (duplicate) {
    throw new ApiError('You already have a pending offer on this listing.', 'conflict', 409);
  }

  const offer: Offer = {
    id: `offer-${Date.now()}`,
    listing_id: listingId,
    listing_title: listing.title,
    listing_path: listing.path,
    city: listing.city,
    partner_id: user.id,
    partner_name: user.name || user.email,
    org_name: user.org_name || user.name || user.email,
    org_type: user.org_type || 'recycler',
    message: payload.message,
    offer_price_inr: payload.offer_price_inr ?? null,
    contact_note: payload.contact_note,
    status: 'pending',
    created_at: new Date().toISOString(),
  };
  mockOffers = [offer, ...mockOffers];
  mockListings = mockListings.map((item) =>
    item.id === listingId
      ? { ...item, offers_count: (item.offers_count ?? 0) + 1 }
      : item,
  );
  return offer;
}

export async function mockListingOffers(listingId: string): Promise<Offer[]> {
  return mockOffers
    .filter((offer) => offer.listing_id === listingId)
    .map((offer) => ({
      ...offer,
      contact_note:
        offer.status === 'accepted'
          ? offer.contact_note || 'Pickup contact (DEMO): +91-00000-00000'
          : null,
    }));
}

export async function mockAcceptOffer(offerId: string): Promise<Offer> {
  const target = mockOffers.find((o) => o.id === offerId);
  if (!target) {
    throw new ApiError('Offer not found.', 'not_found', 404);
  }
  if (target.status !== 'pending') {
    throw new ApiError('Only pending offers can be accepted.', 'conflict', 409);
  }

  mockOffers = mockOffers.map((o) => {
    if (o.listing_id !== target.listing_id) return o;
    if (o.id === offerId) {
      return {
        ...o,
        status: 'accepted',
        contact_note: o.contact_note || 'Pickup contact (DEMO): +91-00000-00000',
      };
    }
    return { ...o, status: 'rejected' };
  });

  mockListings = mockListings.map((listing) =>
    listing.id === target.listing_id
      ? { ...listing, status: 'claimed', claimed_offer_id: offerId }
      : listing,
  );

  return mockOffers.find((o) => o.id === offerId)!;
}

export async function mockRejectOffer(offerId: string): Promise<Offer> {
  const target = mockOffers.find((o) => o.id === offerId);
  if (!target) {
    throw new ApiError('Offer not found.', 'not_found', 404);
  }
  if (target.status !== 'pending') {
    throw new ApiError('Only pending offers can be rejected.', 'conflict', 409);
  }
  mockOffers = mockOffers.map((o) => (o.id === offerId ? { ...o, status: 'rejected' } : o));
  return mockOffers.find((o) => o.id === offerId)!;
}

export async function mockCompleteListing(listingId: string): Promise<Listing> {
  const target = mockListings.find((l) => l.id === listingId);
  if (!target) {
    throw new ApiError('Listing not found.', 'not_found', 404);
  }
  if (target.status !== 'claimed') {
    throw new ApiError('Only claimed listings can be marked completed.', 'conflict', 409);
  }
  mockListings = mockListings.map((l) =>
    l.id === listingId ? { ...l, status: 'completed' } : l,
  );
  return mockListings.find((l) => l.id === listingId)!;
}

export async function mockMyOffers(token?: string | null): Promise<Offer[]> {
  const user = await requireMockUser(token ?? null);
  return mockOffers
    .filter((offer) => offer.partner_id === user.id)
    .map((offer) => {
      const parent = mockListings.find((l) => l.id === offer.listing_id);
      return {
        ...offer,
        listing_title: offer.listing_title ?? parent?.title,
        listing_path: offer.listing_path ?? parent?.path,
        city: offer.city ?? parent?.city,
      };
    });
}

export async function mockGetImpact(): Promise<ImpactSummary> {
  const completed = mockListings.filter((l) => l.status === 'completed');
  const donated = 1 + completed.filter((l) => l.path === 'donate').length;
  const sold = 1 + completed.filter((l) => l.path === 'sell').length;
  const recycled = 1 + completed.filter((l) => l.path === 'recycle').length;
  const extraValue = completed.reduce((sum, l) => sum + (l.price_expected_inr ?? 0), 0);

  return {
    plans_made: 3,
    donated,
    sold,
    recycled,
    co2e_saved_kg_total: 8.6 + completed.length * 1.8,
    inr_value_total: 420 + extraValue,
  };
}
