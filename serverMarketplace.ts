import { Router, type Request, type Response } from 'express';
import { INITIAL_CATEGORIES, INITIAL_PRODUCTS } from './src/data/mockData.ts';

export function createMarketplaceRouter(): Router {
  const router = Router();

  // Pre-map categories into the exact ApiCategory shape expected by marketplaceApi.ts
  const apiCategories = INITIAL_CATEGORIES.map((c) => ({
    id: c.id,
    name: c.name,
    slug: c.slug,
    description: c.description || '',
    image: c.image || null,
    display_image: c.image || null,
    is_active: true,
  }));

  // Pre-map products into the exact ApiProduct shape required by isApiProduct()
  const apiProducts = INITIAL_PRODUCTS.map((p) => {
    const priceNum = typeof p.price === 'number' && Number.isFinite(p.price) ? p.price : 100;
    const discountNum = typeof p.discount_price === 'number' && Number.isFinite(p.discount_price)
      ? p.discount_price
      : null;
    const displayNum = discountNum !== null && discountNum < priceNum ? discountNum : priceNum;

    return {
      id: p.id,
      name: p.name,
      localized_name: p.name_bn || p.name,
      description: p.description || '',
      localized_description: p.description_bn || p.description || '',
      slug: p.slug,
      brand_name: p.brand_name || null,
      seller_name: p.seller_name || 'NexHaat Verified Merchant',
      price: priceNum.toFixed(2),
      discount_price: discountNum !== null ? discountNum.toFixed(2) : null,
      display_price: displayNum.toFixed(2),
      stock: typeof p.stock_quantity === 'number' && Number.isSafeInteger(p.stock_quantity) ? p.stock_quantity : 30,
      sku: p.sku || `NH-${p.id}`,
      image: p.image || null,
      display_image: p.image || null,
      is_available: p.is_available ?? true,
      is_featured: p.is_featured ?? false,
      moderation_status: p.moderation_status || ('approved' as const),
      category_id: p.category_id,
      seller_id: p.seller_id || 1,
      rating: typeof p.rating === 'number' ? Math.min(5, Math.max(0, p.rating)) : 4.8,
      review_count: typeof p.review_count === 'number' ? p.review_count : 12,
      variants: Array.isArray(p.variants)
        ? p.variants.map((v, idx) => ({
            id: idx + 1,
            variant_uid: v.id,
            option_name: v.name || 'Standard',
            option_value: v.name_bn || v.name || 'সাধারণ',
            price: (displayNum + (v.priceModifier || 0)).toFixed(2),
            stock: typeof v.stock === 'number' ? v.stock : 15,
            sku: v.sku || `${p.sku || p.id}-v${idx + 1}`,
            image: v.image || p.image || null,
            color_hex: v.color_hex || null,
            attributes: v.attributes || undefined,
            attributes_bn: v.attributes_bn || undefined,
          }))
        : undefined,
    };
  });

  // CSRF token endpoint
  router.get('/auth/csrf', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        csrf_token: 'nexhaat-secure-local-csrf-token',
      },
    });
  });

  // User session endpoint: returns 401 when no active session
  router.get('/auth/me', (_req: Request, res: Response) => {
    res.status(401).json({
      success: false,
      error: {
        code: 'UNAUTHENTICATED',
        message: 'No active marketplace session.',
      },
    });
  });

  // 2FA status endpoint
  router.get('/auth/2fa/status', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        enabled: false,
        confirmed_at: null,
        backup_codes_remaining: 0,
      },
    });
  });

  // Catalog Categories
  router.get('/categories', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: apiCategories,
    });
  });

  // Catalog Category by slug
  router.get('/categories/:slug', (req: Request, res: Response) => {
    const slug = req.params.slug;
    const category = apiCategories.find((c) => c.slug === slug);
    if (!category) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Category not found' },
      });
    }

    let filtered = apiProducts.filter((p) => p.category_id === category.id);
    const brandsParam = typeof req.query.brands === 'string'
      ? req.query.brands.split(',').map((b) => b.trim().toLowerCase()).filter(Boolean)
      : [];
    if (brandsParam.length > 0) {
      filtered = filtered.filter((p) => p.brand_name && brandsParam.includes(p.brand_name.toLowerCase()));
    }
    if (req.query.express === '1' || req.query.express === 'true') {
      filtered = filtered.filter((p) => p.is_featured || (p.rating ?? 0) >= 4.8);
    }
    const page = Math.max(1, parseInt(String(req.query.page || '1'), 10));
    const limit = Math.max(1, Math.min(100, parseInt(String(req.query.limit || '24'), 10)));
    const start = (page - 1) * limit;
    const paginated = filtered.slice(start, start + limit);

    return res.json({
      success: true,
      data: paginated,
      pagination: {
        page,
        limit,
        total: filtered.length,
      },
    });
  });

  // Dynamic list of unique brands with counts
  router.get('/brands', (_req: Request, res: Response) => {
    const counts: Record<string, number> = {};
    apiProducts.forEach((p) => {
      if (p.brand_name) {
        counts[p.brand_name] = (counts[p.brand_name] || 0) + 1;
      }
    });
    const brands = Object.entries(counts)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);
    res.json({
      success: true,
      data: brands,
    });
  });

  // Catalog Products with filtering, search, and pagination
  router.get('/products', (req: Request, res: Response) => {
    let items = [...apiProducts];

    const q = typeof req.query.q === 'string' ? req.query.q.trim().toLowerCase() : '';
    if (q) {
      items = items.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          (p.localized_name && p.localized_name.toLowerCase().includes(q)) ||
          p.description.toLowerCase().includes(q) ||
          (p.localized_description && p.localized_description.toLowerCase().includes(q)) ||
          (p.brand_name && p.brand_name.toLowerCase().includes(q)) ||
          (p.seller_name && p.seller_name.toLowerCase().includes(q)),
      );
    }

    const categoryId = req.query.category_id ? parseInt(String(req.query.category_id), 10) : undefined;
    if (categoryId && Number.isFinite(categoryId)) {
      items = items.filter((p) => p.category_id === categoryId);
    }

    const brandsParam = typeof req.query.brands === 'string'
      ? req.query.brands.split(',').map((b) => b.trim().toLowerCase()).filter(Boolean)
      : [];
    if (brandsParam.length > 0) {
      items = items.filter((p) => p.brand_name && brandsParam.includes(p.brand_name.toLowerCase()));
    }

    if (req.query.express === '1' || req.query.express === 'true') {
      items = items.filter((p) => p.is_featured || (p.rating ?? 0) >= 4.8);
    }

    if (req.query.in_stock === '1' || req.query.in_stock === 'true') {
      items = items.filter((p) => p.stock > 0 && p.is_available);
    }

    if (req.query.discount === '1' || req.query.discount === 'true') {
      items = items.filter((p) => p.discount_price !== null && Number(p.discount_price) < Number(p.price));
    }

    const minPrice = parseFloat(String(req.query.min_price || ''));
    if (!isNaN(minPrice)) {
      items = items.filter((p) => Number(p.display_price) >= minPrice);
    }

    const maxPrice = parseFloat(String(req.query.max_price || ''));
    if (!isNaN(maxPrice)) {
      items = items.filter((p) => Number(p.display_price) <= maxPrice);
    }

    const minRating = parseFloat(String(req.query.min_rating || ''));
    if (!isNaN(minRating)) {
      items = items.filter((p) => (p.rating ?? 0) >= minRating);
    }

    const sort = String(req.query.sort || 'featured');
    if (sort === 'price_asc') {
      items.sort((a, b) => Number(a.display_price) - Number(b.display_price));
    } else if (sort === 'price_desc') {
      items.sort((a, b) => Number(b.display_price) - Number(a.display_price));
    } else if (sort === 'newest') {
      items.sort((a, b) => b.id - a.id);
    }

    const page = Math.max(1, parseInt(String(req.query.page || '1'), 10));
    const limit = Math.max(1, Math.min(100, parseInt(String(req.query.limit || '24'), 10)));
    const start = (page - 1) * limit;
    const paginated = items.slice(start, start + limit);

    return res.json({
      success: true,
      data: paginated,
      pagination: {
        page,
        limit,
        total: items.length,
      },
    });
  });

  // Product detail by ID or Slug
  router.get('/products/:idOrSlug', (req: Request, res: Response) => {
    const idOrSlug = req.params.idOrSlug;
    const id = parseInt(idOrSlug, 10);
    const product = apiProducts.find((p) => (!isNaN(id) && p.id === id) || p.slug === idOrSlug);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found' },
      });
    }
    return res.json({
      success: true,
      data: product,
    });
  });

  // Cart store (in-memory per dev session)
  interface ServerCartItem {
    key: string;
    product_id: number;
    variant_id: number | null;
    variant_name?: string | null;
    quantity: number;
    available_stock: number;
    price: string;
    subtotal: string;
  }
  let serverCartItems: ServerCartItem[] = [];

  // Product variants endpoint
  router.get('/products/:idOrSlug/variants', (req: Request, res: Response) => {
    const idOrSlug = req.params.idOrSlug;
    const id = parseInt(idOrSlug, 10);
    const product = apiProducts.find((p) => (!isNaN(id) && p.id === id) || p.slug === idOrSlug);
    if (!product) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product not found.' },
      });
    }
    return res.json({
      success: true,
      data: {
        product_id: product.id,
        variants: product.variants || [],
      },
    });
  });

  // Cart: Get cart
  router.get('/cart', (_req: Request, res: Response) => {
    const subtotal = serverCartItems
      .reduce((acc, item) => acc + Number(item.subtotal), 0)
      .toFixed(2);
    res.json({
      success: true,
      data: {
        items: serverCartItems,
        subtotal,
      },
    });
  });

  // Cart: Add Item (Server-Authoritative Validation)
  router.post('/cart/items', (req: Request, res: Response) => {
    const body = req.body || {};
    const productId = body.product_id;
    if (typeof productId !== 'number' || !Number.isSafeInteger(productId) || productId <= 0) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'product_id must be a valid integer.' },
      });
    }

    const product = apiProducts.find((p) => p.id === productId);
    if (!product || !product.is_available) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Product is unavailable.' },
      });
    }

    const activeVariants = product.variants || [];
    const variantIdRaw = body.variant_id;

    // If product has active variants and variant_id is missing/empty
    if (activeVariants.length > 0 && (variantIdRaw === null || variantIdRaw === undefined || variantIdRaw === '')) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'Choose an active product variant.' },
      });
    }

    let matchedVariant: (typeof activeVariants)[0] | undefined;
    if (variantIdRaw !== null && variantIdRaw !== undefined && variantIdRaw !== '') {
      matchedVariant = activeVariants.find(
        (v) =>
          v.id === Number(variantIdRaw) ||
          (v as any).variant_uid === String(variantIdRaw) ||
          v.sku === String(variantIdRaw)
      );
      if (!matchedVariant) {
        return res.status(404).json({
          success: false,
          error: { code: 'NOT_FOUND', message: 'Product variant not found.' },
        });
      }
    }

    const availableStock = matchedVariant ? matchedVariant.stock : product.stock;
    if (availableStock <= 0) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Product is out of stock.' },
      });
    }

    const quantity = body.quantity ?? 1;
    if (typeof quantity !== 'number' || !Number.isSafeInteger(quantity) || quantity < 1 || quantity > 20) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'quantity must be between 1 and 20.' },
      });
    }

    if (quantity > availableStock) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
      });
    }

    const itemKey = matchedVariant ? `${product.id}:${matchedVariant.id}` : String(product.id);
    const unitPrice = matchedVariant ? matchedVariant.price : product.display_price;
    const existingIndex = serverCartItems.findIndex((i) => i.key === itemKey);

    if (existingIndex > -1) {
      const newQty = serverCartItems[existingIndex].quantity + quantity;
      if (newQty > availableStock) {
        return res.status(409).json({
          success: false,
          error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
        });
      }
      serverCartItems[existingIndex].quantity = newQty;
      serverCartItems[existingIndex].subtotal = (Number(unitPrice) * newQty).toFixed(2);
    } else {
      serverCartItems.push({
        key: itemKey,
        product_id: product.id,
        variant_id: matchedVariant ? matchedVariant.id : null,
        variant_name: matchedVariant ? matchedVariant.option_name : null,
        quantity,
        available_stock: availableStock,
        price: unitPrice,
        subtotal: (Number(unitPrice) * quantity).toFixed(2),
      });
    }

    return res.status(201).json({
      success: true,
      data: {
        message: 'Cart item added.',
        items: serverCartItems,
      },
    });
  });

  // Cart: Update quantity
  router.patch('/cart/items/:key', (req: Request, res: Response) => {
    const key = decodeURIComponent(req.params.key);
    const item = serverCartItems.find((i) => i.key === key);
    if (!item) {
      return res.status(404).json({
        success: false,
        error: { code: 'NOT_FOUND', message: 'Cart item not found.' },
      });
    }
    const quantity = req.body.quantity;
    if (typeof quantity !== 'number' || !Number.isSafeInteger(quantity) || quantity < 0 || quantity > 20) {
      return res.status(422).json({
        success: false,
        error: { code: 'VALIDATION_ERROR', message: 'quantity must be between 0 and 20.' },
      });
    }
    if (quantity === 0) {
      serverCartItems = serverCartItems.filter((i) => i.key !== key);
      return res.json({ success: true, data: { items: serverCartItems } });
    }
    if (quantity > item.available_stock) {
      return res.status(409).json({
        success: false,
        error: { code: 'OUT_OF_STOCK', message: 'Requested quantity exceeds available stock.' },
      });
    }
    item.quantity = quantity;
    item.subtotal = (Number(item.price) * quantity).toFixed(2);
    return res.json({ success: true, data: { items: serverCartItems } });
  });

  // Cart: Delete Item
  router.delete('/cart/items/:key', (req: Request, res: Response) => {
    const key = decodeURIComponent(req.params.key);
    serverCartItems = serverCartItems.filter((i) => i.key !== key);
    return res.json({ success: true, data: { message: 'Item removed from cart.', items: serverCartItems } });
  });

  // Cart: Clear
  router.delete('/cart', (_req: Request, res: Response) => {
    serverCartItems = [];
    return res.json({ success: true, data: { message: 'Cart cleared.' } });
  });

  // Checkout (Validates live stock & decrements authoritative inventory)
  router.post('/checkout', (req: Request, res: Response) => {
    const body = req.body || {};
    const customerName = String(body.customer_name || 'Customer').trim();
    const phone = String(body.phone || '').trim();
    const address = String(body.address || '').trim();
    const paymentMethod = body.payment_method === 'cod' ? 'cod' : 'sslcommerz';

    // Validate live stock of every cart item before order creation
    for (const item of serverCartItems) {
      const product = apiProducts.find((p) => p.id === item.product_id);
      if (!product || !product.is_available) {
        return res.status(409).json({
          success: false,
          error: {
            code: 'OUT_OF_STOCK',
            message: 'Product is no longer available.',
          },
        });
      }
      let currentStock = product.stock;
      let variantName = '';
      if (item.variant_id) {
        const v = product.variants?.find((varItem) => varItem.id === item.variant_id);
        if (!v) {
          return res.status(409).json({
            success: false,
            error: {
              code: 'OUT_OF_STOCK',
              message: 'Product variant is no longer available.',
            },
          });
        }
        currentStock = v.stock;
        variantName = v.option_name;
      }
      if (currentStock < item.quantity) {
        return res.status(409).json({
          success: false,
          error: {
            code: 'OUT_OF_STOCK',
            message: `Item "${product.name}"${variantName ? ` (${variantName})` : ''} is no longer available in the requested quantity. Current stock: ${currentStock}.`,
          },
        });
      }
    }

    // Decrement stock for confirmed checkout
    for (const item of serverCartItems) {
      const product = apiProducts.find((p) => p.id === item.product_id);
      if (product) {
        if (item.variant_id && product.variants) {
          const v = product.variants.find((varItem) => varItem.id === item.variant_id);
          if (v) v.stock = Math.max(0, v.stock - item.quantity);
        } else {
          product.stock = Math.max(0, product.stock - item.quantity);
        }
      }
    }

    const orderNumber = `NH-ORD-${Date.now().toString().slice(-6)}`;
    const itemsSubtotal = serverCartItems.reduce((acc, i) => acc + Number(i.subtotal), 0).toFixed(2);
    const deliveryFee = '60.00';
    const totalAmount = (Number(itemsSubtotal) + Number(deliveryFee)).toFixed(2);

    const createdOrder = {
      id: 1,
      order_number: orderNumber,
      status: 'pending',
      payment_method: paymentMethod,
      payment_status: paymentMethod === 'cod' ? null : 'pending',
      customer_name: customerName,
      phone,
      email: 'customer@nexhaat.test',
      address,
      items_subtotal: itemsSubtotal,
      delivery_fee: deliveryFee,
      discount_amount: '0.00',
      promotion_code: body.promotion_code || null,
      total: totalAmount,
      created_at: new Date().toISOString(),
      items: serverCartItems.map((item) => {
        const p = apiProducts.find((prod) => prod.id === item.product_id);
        return {
          product_id: item.product_id,
          name: p ? p.name : 'Marketplace Item',
          variant_label: item.variant_name || null,
          price: item.price,
          quantity: item.quantity,
          subtotal: item.subtotal,
        };
      }),
    };

    // Reset server cart
    serverCartItems = [];

    if (paymentMethod === 'cod') {
      return res.json({
        success: true,
        data: {
          orders: [createdOrder],
        },
      });
    }

    return res.json({
      success: true,
      data: {
        orders: [createdOrder],
        checkout_group: `NH-GRP-${Date.now().toString().slice(-6)}`,
        payment_status: 'pending',
        checkout_url: `https://sandbox.sslcommerz.com/gwprocess/v4/simulator?order=${orderNumber}`,
        payment_status_url: `/api/v1/payments/${orderNumber}`,
      },
    });
  });

  // Wishlist
  router.get('/wishlist', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: { count: 0, products: [] },
    });
  });

  router.post('/wishlist/items', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: { message: 'Item added to wishlist' },
    });
  });

  // Orders
  router.get('/orders', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: [],
    });
  });

  // Order tracking timeline
  router.get('/orders/:orderNumber/timeline', (req: Request, res: Response) => {
    const orderNumber = req.params.orderNumber;
    const now = Date.now();
    res.json({
      success: true,
      data: {
        order_number: orderNumber,
        status: 'shipped',
        delivery_status: 'out_for_delivery',
        events: [
          {
            id: 1,
            event_type: 'created',
            new_status: 'confirmed',
            description: 'Order placed and verified by NexHaat',
            actor_role: 'system',
            created_at: new Date(now - 80 * 60 * 1000).toISOString(),
          },
          {
            id: 2,
            event_type: 'status',
            previous_status: 'confirmed',
            new_status: 'processing',
            description: 'Seller packaged the products with cold-chain care',
            actor_role: 'seller',
            created_at: new Date(now - 55 * 60 * 1000).toISOString(),
          },
          {
            id: 3,
            event_type: 'delivery',
            previous_status: 'processing',
            new_status: 'shipped',
            description: 'Package picked up from seller hub for transit',
            carrier: 'NexHaat Express Fleet',
            tracking_reference: `NX-EXP-${orderNumber.slice(-4)}`,
            actor_role: 'rider',
            created_at: new Date(now - 30 * 60 * 1000).toISOString(),
          },
          {
            id: 4,
            event_type: 'delivery',
            previous_status: 'shipped',
            new_status: 'out_for_delivery',
            description: 'Express rider is heading towards recipient address',
            carrier: 'NexHaat Express',
            tracking_reference: `NX-EXP-${orderNumber.slice(-4)}`,
            actor_role: 'rider',
            created_at: new Date(now - 12 * 60 * 1000).toISOString(),
          },
        ],
      },
    });
  });

  // Notifications
  router.get('/notifications', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: { notifications: [] },
    });
  });

  router.post('/notifications/read-all', (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: { count: 0 },
    });
  });

  // Product reviews
  router.get('/reviews/product/:id', (req: Request, res: Response) => {
    const productId = parseInt(req.params.id, 10);
    res.json({
      success: true,
      data: {
        reviews: [
          {
            id: 1,
            product_id: productId,
            rating: 5,
            comment: 'অসাধারণ কোয়ালিটি! খুব দ্রুত ডেলিভারি পেয়েছি। ধন্যবাদ NexHaat!',
            author_name: 'সাদিয়া ইসলাম',
            created_at: new Date().toISOString(),
            status: 'approved',
            verified_purchase: true,
            helpful_count: 5,
            viewer_helpful: false,
          },
        ],
        total: 1,
      },
    });
  });

  return router;
}
