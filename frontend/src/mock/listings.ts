import type {
  CreateListingPayload,
  CreateOfferPayload,
  ImpactSummary,
  Listing,
  Offer,
} from '../types';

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
    contact_note: null,
    status: 'pending',
    created_at: '2026-12-04T09:15:00Z',
  },
];

export async function mockCreateListing(payload: CreateListingPayload): Promise<Listing> {
  const created: Listing = {
    id: `listing-${Date.now()}`,
    user_id: 'user-citizen-demo',
    item_id: payload.item_id,
    path: payload.path,
    title: payload.title,
    description: payload.description,
    category: 'household_item',
    condition_label: 'good',
    city: 'Bengaluru',
    price_expected_inr: payload.price_expected_inr ?? null,
    status: 'open',
    claimed_offer_id: null,
    offers_count: 0,
    created_at: new Date().toISOString(),
  };
  mockListings = [created, ...mockListings];
  return created;
}

export async function mockMyListings(): Promise<Listing[]> {
  return mockListings.filter((listing) => listing.user_id === 'user-citizen-demo');
}

export async function mockPartnerListings(city?: string): Promise<Listing[]> {
  const normalizedCity = city?.trim().toLowerCase();
  return mockListings
    .filter((listing) => {
      if (listing.status !== 'open') return false;
      if (normalizedCity && listing.city.toLowerCase() !== normalizedCity) return false;
      return true;
    })
    .map(({ user_id: _omit, ...rest }) => rest);
}

export async function mockCreateOffer(
  listingId: string,
  payload: CreateOfferPayload,
): Promise<Offer> {
  const offer: Offer = {
    id: `offer-${Date.now()}`,
    listing_id: listingId,
    partner_id: 'user-partner-verified-demo',
    partner_name: 'Ravi Demo',
    org_name: 'DEMO GreenCycle Hub',
    org_type: 'recycler',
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
    throw new Error('Offer not found.');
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
    throw new Error('Offer not found.');
  }
  mockOffers = mockOffers.map((o) => (o.id === offerId ? { ...o, status: 'rejected' } : o));
  return mockOffers.find((o) => o.id === offerId)!;
}

export async function mockCompleteListing(listingId: string): Promise<Listing> {
  const target = mockListings.find((l) => l.id === listingId);
  if (!target) {
    throw new Error('Listing not found.');
  }
  mockListings = mockListings.map((l) =>
    l.id === listingId ? { ...l, status: 'completed' } : l,
  );
  return mockListings.find((l) => l.id === listingId)!;
}

export async function mockMyOffers(): Promise<Offer[]> {
  return mockOffers;
}

export async function mockGetImpact(): Promise<ImpactSummary> {
  return {
    plans_made: 3,
    donated: 1,
    sold: 1,
    recycled: 1,
    co2e_saved_kg_total: 8.6,
    inr_value_total: 420,
  };
}
