# -*- coding: utf-8 -*-
"""Small helpers shared by the Cyllo Studio controllers and models."""
from odoo.orm.registry import _CACHES_BY_KEY


def clear_orm_caches(env, *cache_names):
    """Invalidate ORM method caches.

    Odoo 20 removed ``Registry.clear_cache()`` and ``Model.clear_caches()``;
    the replacement is ``Transaction.invalidate_ormcache(cache_name)``, which
    also signals the other workers when the transaction commits.  Called with
    no names it clears every cache, like ``registry.clear_cache()`` used to.
    """
    for name in cache_names or tuple(_CACHES_BY_KEY):
        env.transaction.invalidate_ormcache(name)
