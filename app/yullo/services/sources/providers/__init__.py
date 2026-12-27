"""Optional refinements for restaurant sites with their own media formats."""
from . import eazydiner, swiggy, zomato


def listing(url):
    if match := eazydiner.venue_listing(url):
        return 'EazyDiner', match[1]
    if swiggy.listing_id(url):
        return 'Swiggy', url.split('/dineout')[0] + '/dineout'
    if base := zomato.zomato_listing_url(url):
        return 'Zomato', base
    return None, None
