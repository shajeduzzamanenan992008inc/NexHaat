import React, { useCallback, useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { Order, Product } from '../types';
import {
  createSellerProduct,
  deactivateSellerProduct,
  fetchSellerDashboard,
  fetchSellerOrders,
  fetchSellerProducts,
  MarketplaceApiError,
  SellerAllowedOrderStatus,
  SellerDashboardStats,
  updateSellerOrderStatus,
  updateSellerProduct,
} from '../lib/marketplaceApi';
import {
  Store, Package, DollarSign, Plus, Edit,
  Trash2, CheckCircle2, Megaphone, Upload, RefreshCw, AlertCircle,
} from 'lucide-react';

export const SellerPortalPage: React.FC = () => {
  const {
    currentUser,
    flaskUser,
    products,
    orders,
    categories,
    addProduct,
    updateProduct,
    deleteProduct,
    updateOrderStatus,
    sponsoredCampaigns,
    addSponsoredCampaign,
    formatPrice,
    showToast,
    t,
  } = useApp();

  const isLiveSeller = flaskUser?.role === 'seller';

  const [activeTab, setActiveTab] = useState<'overview' | 'products' | 'orders' | 'ads'>('overview');
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [isAdModalOpen, setIsAdModalOpen] = useState(false);
  const [editingStockId, setEditingStockId] = useState<number | null>(null);
  const [editingStockValue, setEditingStockValue] = useState<string>('');

  // Live Flask seller state
  const [liveStats, setLiveStats] = useState<SellerDashboardStats | null>(null);
  const [liveProducts, setLiveProducts] = useState<Product[]>([]);
  const [liveOrders, setLiveOrders] = useState<Order[]>([]);
  const [isLoadingLive, setIsLoadingLive] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // New product form states
  const [name, setName] = useState('');
  const [nameBn, setNameBn] = useState('');
  const [categorySlug, setCategorySlug] = useState('fruits-vegetables');
  const [price, setPrice] = useState('');
  const [discountPrice, setDiscountPrice] = useState('');
  const [stock, setStock] = useState('50');
  const [unit, setUnit] = useState('1 kg Bag');
  const [image, setImage] = useState('https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=800&q=80');
  const [description, setDescription] = useState('');
  const [isHalal, setIsHalal] = useState(true);

  // Ad campaign form states
  const [adName, setAdName] = useState('');
  const [adProductId, setAdProductId] = useState<number>(101);
  const [dailyBudget, setDailyBudget] = useState('500');
  const [cpcBid, setCpcBid] = useState('3.50');

  const formatApiError = useCallback((error: unknown, fallback: string): string => {
    if (error instanceof MarketplaceApiError) {
      if (error.status === 401) {
        return t(
          'Your seller session has expired. Please sign in again to continue.',
          'আপনার সেলার সেশনের মেয়াদ শেষ হয়েছে। অনুগ্রহ করে আবার সাইন ইন করুন।',
        );
      }
      if (error.status === 403) {
        return t(
          'Seller account approval or permissions are required for this action.',
          'এই কাজের জন্য অনুমোদিত সেলার অ্যাকাউন্ট প্রয়োজন।',
        );
      }
      return error.message || fallback;
    }
    return fallback;
  }, [t]);

  const loadLiveSellerData = useCallback(async () => {
    if (!isLiveSeller) return;
    setIsLoadingLive(true);
    setLiveError(null);
    try {
      const [stats, fetchedProducts, fetchedOrders] = await Promise.all([
        fetchSellerDashboard(),
        fetchSellerProducts(categories),
        fetchSellerOrders(),
      ]);
      setLiveStats(stats);
      setLiveProducts(fetchedProducts);
      setLiveOrders(fetchedOrders);
    } catch (error) {
      setLiveError(formatApiError(error, t('Could not load seller data from the server.', 'সার্ভার থেকে সেলার তথ্য লোড করা যায়নি।')));
    } finally {
      setIsLoadingLive(false);
    }
  }, [isLiveSeller, categories, formatApiError, t]);

  useEffect(() => {
    void loadLiveSellerData();
  }, [loadLiveSellerData]);

  // Displayed collections: authoritative Flask data when signed in as seller, local preview otherwise
  const sellerProducts = isLiveSeller
    ? liveProducts
    : products.filter((p) => p.seller_name.includes('Dhaka Fresh') || p.seller_id === 1);
  const sellerOrders = isLiveSeller ? liveOrders : orders;
  const totalStoreOrders = isLiveSeller ? (liveStats?.pending_orders ?? liveOrders.length) : orders.length;
  const storeRevenue = isLiveSeller
    ? Number(liveStats?.sales ?? 0)
    : orders.reduce((sum, ord) => sum + ord.total_amount, 0);

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    const cat = categories.find((c) => c.slug === categorySlug) || categories[0];
    if (!cat) {
      showToast(t('No active category is available.', 'কোনো সক্রিয় ক্যাটাগরি পাওয়া যায়নি।'), 'warning');
      return;
    }

    if (isLiveSeller) {
      const parsedPrice = Number(price);
      const parsedDiscount = discountPrice ? Number(discountPrice) : null;
      const parsedStock = Number.parseInt(stock, 10);
      if (!Number.isFinite(parsedPrice) || parsedPrice < 0) {
        showToast(t('Enter a valid non-negative price.', 'সঠিক মূল্য লিখুন।'), 'warning');
        return;
      }
      if (!Number.isSafeInteger(parsedStock) || parsedStock < 0) {
        showToast(t('Enter a valid stock quantity.', 'সঠিক স্টক সংখ্যা লিখুন।'), 'warning');
        return;
      }
      setIsSubmitting(true);
      try {
        await createSellerProduct(
          {
            name: name.trim(),
            description: description.trim() || 'Product details supplied by the seller.',
            category_id: cat.id,
            original_locale: 'en_US',
            price: parsedPrice.toFixed(2),
            discount_price: parsedDiscount !== null && Number.isFinite(parsedDiscount) ? parsedDiscount.toFixed(2) : null,
            stock_quantity: parsedStock,
            ...(nameBn.trim()
              ? {
                  translations: {
                    bn_BD: {
                      name: nameBn.trim(),
                      description: description.trim() || nameBn.trim(),
                    },
                  },
                }
              : {}),
          },
          categories,
        );
        showToast(
          t('Product submitted for Admin review.', 'পণ্যটি অ্যাডমিন পর্যালোচনার জন্য জমা দেওয়া হয়েছে।'),
          'success',
        );
        await loadLiveSellerData();
      } catch (error) {
        showToast(formatApiError(error, t('Failed to submit product.', 'পণ্য জমা দেওয়া যায়নি।')), 'error');
        return;
      } finally {
        setIsSubmitting(false);
      }
    } else {
      addProduct({
        seller_id: 1,
        seller_name: currentUser.storeName || 'Dhaka Fresh & Agro Haat',
        seller_location: 'Karwan Bazar, Dhaka',
        category_id: cat.id,
        category_slug: cat.slug,
        name,
        name_bn: nameBn || name,
        slug: name.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '-' + Date.now().toString().slice(-4),
        description: description || 'Product details supplied by the seller.',
        description_bn: 'খামারের তাজা সংগৃহীত উন্নতমানের পণ্য।',
        image: image || 'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=800&q=80',
        price: Number(price) || 100,
        discount_price: discountPrice ? Number(discountPrice) : undefined,
        stock_quantity: Number(stock) || 0,
        is_available: true,
        is_featured: false,
        unit,
        unit_bn: unit,
        food_details: {
          isHalal,
          origin: 'Dhaka Division, Bangladesh',
          shelfLife: 'Fresh Daily',
        },
      });
    }

    setIsAddModalOpen(false);
    setName('');
    setNameBn('');
    setDescription('');
    setPrice('');
    setDiscountPrice('');
  };

  const handleCreateAd = (e: React.FormEvent) => {
    e.preventDefault();
    if (!adName.trim()) return;

    addSponsoredCampaign({
      seller_id: 1,
      product_id: Number(adProductId),
      campaign_name: adName.trim(),
      daily_budget: Number(dailyBudget) || 500,
      cpc: Number(cpcBid) || 3.0,
      status: 'active',
    });

    setIsAdModalOpen(false);
    setAdName('');
  };

  const handleBulkUploadCSV = () => {
    showToast(
      t(
        'Bulk CSV upload is unavailable in this workspace. Use "Add Product" to create listings.',
        'এই ওয়ার্কস্পেসে বাল্ক সিএসভি আপলোড চালু নেই। পণ্য যুক্ত করতে "নতুন পণ্য" ব্যবহার করুন।',
      ),
      'info',
    );
  };

  const handleSaveStock = async (product: Product) => {
    const parsed = Number.parseInt(editingStockValue, 10);
    if (!Number.isSafeInteger(parsed) || parsed < 0) {
      showToast(t('Enter a valid stock quantity (0 or greater).', 'সঠিক স্টক সংখ্যা লিখুন (০ বা তার বেশি)।'), 'warning');
      return;
    }

    if (isLiveSeller) {
      setIsSubmitting(true);
      try {
        await updateSellerProduct(
          product.id,
          {
            name: product.name,
            description: product.description || product.name,
            slug: product.slug,
            category_id: product.category_id,
            price: product.price.toFixed(2),
            discount_price: product.discount_price !== undefined ? product.discount_price.toFixed(2) : null,
            stock_quantity: parsed,
          },
          categories,
        );
        showToast(
          t('Stock updated and resubmitted for Admin review.', 'স্টক হালনাগাদ হয়েছে এবং অ্যাডমিন পর্যালোচনায় পাঠানো হয়েছে।'),
          'success',
        );
        await loadLiveSellerData();
      } catch (error) {
        showToast(formatApiError(error, t('Failed to update stock.', 'স্টক হালনাগাদ করা যায়নি।')), 'error');
        return;
      } finally {
        setIsSubmitting(false);
      }
    } else {
      updateProduct({ ...product, stock_quantity: parsed });
    }

    setEditingStockId(null);
    setEditingStockValue('');
  };

  const handleDeactivateProduct = async (productId: number) => {
    if (isLiveSeller) {
      setIsSubmitting(true);
      try {
        await deactivateSellerProduct(productId);
        showToast(t('Product deactivated on the server.', 'পণ্যটি সার্ভারে নিষ্ক্রিয় করা হয়েছে।'), 'info');
        await loadLiveSellerData();
      } catch (error) {
        showToast(formatApiError(error, t('Failed to deactivate product.', 'পণ্য নিষ্ক্রিয় করা যায়নি।')), 'error');
      } finally {
        setIsSubmitting(false);
      }
    } else {
      deleteProduct(productId);
    }
  };

  const handleLiveOrderTransition = async (order: Order, nextStatus: SellerAllowedOrderStatus) => {
    const numericId = Number(order.id);
    if (!Number.isSafeInteger(numericId) || numericId <= 0) {
      showToast(t('Invalid order reference.', 'অর্ডারের তথ্য সঠিক নয়।'), 'error');
      return;
    }
    setIsSubmitting(true);
    try {
      await updateSellerOrderStatus(numericId, { status: nextStatus });
      showToast(t(`Order updated to ${nextStatus}.`, `অর্ডার স্ট্যাটাস ${nextStatus} করা হয়েছে।`), 'success');
      await loadLiveSellerData();
    } catch (error) {
      showToast(formatApiError(error, t('Could not update order status.', 'অর্ডার স্ট্যাটাস পরিবর্তন করা যায়নি।')), 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-8 pb-16">
      {/* Mode indicator banner */}
      {!isLiveSeller ? (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
          <div>
            <strong className="font-bold">
              {t('Preview Mode (Local Workspace)', 'প্রিভিউ মোড (লোকাল ওয়ার্কস্পেস)')}
            </strong>{' '}
            <span>
              {t(
                'Sign in with an approved Seller account on the Flask backend to manage live products and orders.',
                'লাইভ পণ্য ও অর্ডার পরিচালনার জন্য অনুমোদিত সেলার অ্যাকাউন্ট দিয়ে সাইন ইন করুন।',
              )}
            </span>
          </div>
        </div>
      ) : null}

      {isLiveSeller && liveError ? (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <span>{liveError}</span>
          </div>
          <button
            type="button"
            onClick={() => void loadLiveSellerData()}
            className="px-3 py-1.5 rounded-xl bg-rose-600 text-white font-bold hover:bg-rose-700 inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{t('Retry', 'আবার চেষ্টা করুন')}</span>
          </button>
        </div>
      ) : null}

      {/* Merchant Header */}
      <div className="p-6 sm:p-8 rounded-3xl bg-slate-900 text-white shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/20 text-amber-300 font-bold text-xs mb-2">
            <Store className="w-4 h-4" />
            <span>{isLiveSeller ? t('CONNECTED SELLER CENTRAL', 'সংযুক্ত সেলার সেন্ট্রাল') : t('SELLER CENTRAL PREVIEW', 'সেলার সেন্ট্রাল প্রিভিউ')}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-white">
            {currentUser.storeName || flaskUser?.email || 'Dhaka Fresh & Agro Haat'}
          </h1>
          <p className="text-xs sm:text-sm text-slate-300 mt-1">
            {isLiveSeller
              ? t(`Signed in as ${flaskUser.email}`, `${flaskUser.email} হিসেবে সাইন ইন করা হয়েছে`)
              : 'Local preview dataset — not connected to live seller ledger'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
          {isLiveSeller ? (
            <button
              type="button"
              onClick={() => void loadLiveSellerData()}
              disabled={isLoadingLive}
              className="px-4 py-3 rounded-2xl bg-slate-800 text-slate-200 text-xs font-bold hover:bg-slate-700 flex items-center gap-2 border border-slate-700 disabled:opacity-60"
            >
              <RefreshCw className={`w-4 h-4 ${isLoadingLive ? 'animate-spin' : ''}`} />
              <span>{t('Refresh', 'রিফ্রেশ')}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={handleBulkUploadCSV}
              className="px-4 py-3 rounded-2xl bg-slate-800 text-slate-200 text-xs font-bold hover:bg-slate-700 flex items-center gap-2 border border-slate-700"
            >
              <Upload className="w-4 h-4" />
              <span>{t('Bulk CSV Upload', 'বাল্ক সিএসভি আপলোড')}</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => setIsAddModalOpen(true)}
            disabled={isSubmitting}
            className="neu-button px-5 py-3 rounded-2xl bg-primary text-white text-xs font-bold hover:bg-primary-hover flex items-center gap-2 shadow-md disabled:opacity-60"
          >
            <Plus className="w-4 h-4" />
            <span>{t('Add Product', 'নতুন পণ্য')}</span>
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <div className="flex items-center justify-between text-muted text-xs mb-2">
            <span>{t('Delivered Sales', 'মোট বিক্রয়')}</span>
            <DollarSign className="w-4 h-4 text-emerald-500" />
          </div>
          <p className="text-xl sm:text-2xl font-black text-ink">
            {isLiveSeller && isLoadingLive && !liveStats ? '...' : formatPrice(storeRevenue)}
          </p>
          <span className="text-[11px] text-slate-500 font-semibold mt-1 block">
            {isLiveSeller ? t('From Flask order ledger', 'ফ্লাস্ক অর্ডার লেজার থেকে') : t('Preview estimate', 'প্রিভিউ হিসাব')}
          </span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <div className="flex items-center justify-between text-muted text-xs mb-2">
            <span>{t('Pending Fulfillment', 'প্যাকেজিং অপেক্ষমাণ')}</span>
            <Package className="w-4 h-4 text-primary" />
          </div>
          <p className="text-xl sm:text-2xl font-black text-ink">
            {isLiveSeller && isLoadingLive && !liveStats ? '...' : totalStoreOrders}
          </p>
          <span className="text-[11px] text-primary font-bold mt-1 block">
            {isLiveSeller ? t('Active store queue', 'সক্রিয় অর্ডার সারি') : t('Preview orders', 'প্রিভিউ অর্ডার')}
          </span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <div className="flex items-center justify-between text-muted text-xs mb-2">
            <span>{t('Active Listings', 'সক্রিয় পণ্য')}</span>
            <Store className="w-4 h-4 text-amber-500" />
          </div>
          <p className="text-xl sm:text-2xl font-black text-ink">
            {isLiveSeller ? (liveStats?.active_products ?? 0) : sellerProducts.filter((p) => p.is_available).length}
          </p>
          <span className="text-[11px] text-slate-500 mt-1 block">
            {isLiveSeller
              ? t(`Out of ${liveStats?.products ?? sellerProducts.length} total`, `মোট ${liveStats?.products ?? sellerProducts.length} টি পণ্যের মধ্যে`)
              : t('Local catalog items', 'লোকাল ক্যাটালগ পণ্য')}
          </span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <div className="flex items-center justify-between text-muted text-xs mb-2">
            <span>{t('Completed Orders', 'সম্পন্ন অর্ডার')}</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          <p className="text-xl sm:text-2xl font-black text-ink">
            {isLiveSeller ? (liveStats?.completed_orders ?? 0) : orders.filter((o) => o.status === 'delivered').length}
          </p>
          <span className="text-[11px] text-emerald-600 font-bold mt-1 block">
            {isLiveSeller ? t('Delivered count', 'ডেলিভার্ড সংখ্যা') : t('Preview count', 'প্রিভিউ সংখ্যা')}
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-border pb-2 overflow-x-auto">
        <button
          onClick={() => setActiveTab('overview')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'overview' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          {t('Store Inventory', 'দোকানের ইনভেন্টরি')} ({sellerProducts.length})
        </button>

        <button
          onClick={() => setActiveTab('orders')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'orders' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          {t('Order Fulfillment', 'অর্ডার ডেলিভারি ও প্যাকেজিং')} ({sellerOrders.length})
        </button>

        <button
          onClick={() => setActiveTab('ads')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'ads' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          {t('Sponsored Product Ads (Preview)', 'স্পন্সরড বিজ্ঞাপন হাব (প্রিভিউ)')} ({sponsoredCampaigns.length})
        </button>
      </div>

      {/* Tab: Store Inventory */}
      {activeTab === 'overview' && (
        <div className="bg-white rounded-3xl border border-border shadow-card overflow-hidden">
          <div className="p-5 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-sm text-ink">{t('Product Catalog Management', 'পণ্য ব্যবস্থাপনা')}</h3>
            <span className="text-xs text-muted">{sellerProducts.length} {t('items listed', 'টি তালিকাভুক্ত')}</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-100 text-slate-500 uppercase tracking-wider text-[11px]">
                <tr>
                  <th className="py-3 px-4">SKU / Product</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Price (৳)</th>
                  <th className="py-3 px-4">Discount (৳)</th>
                  <th className="py-3 px-4">Stock</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sellerProducts.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-muted">
                      {isLoadingLive
                        ? t('Loading your store inventory...', 'আপনার দোকানের ইনভেন্টরি লোড হচ্ছে...')
                        : t('No products listed yet. Click "Add Product" to submit a listing.', 'এখনও কোনো পণ্য যুক্ত করা হয়নি।')}
                    </td>
                  </tr>
                ) : (
                  sellerProducts.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 px-4 flex items-center gap-3">
                        {p.image ? (
                          <img src={p.image} alt={p.name} className="w-10 h-10 rounded-lg object-cover shrink-0" />
                        ) : (
                          <div className="w-10 h-10 rounded-lg bg-slate-100 shrink-0" />
                        )}
                        <div>
                          <p className="font-bold text-ink">{p.name}</p>
                          <p className="text-[11px] text-muted font-mono">{p.sku || '-'} • {p.unit}</p>
                        </div>
                      </td>
                      <td className="py-3 px-4 capitalize">{p.category_slug.replace('-', ' ')}</td>
                      <td className="py-3 px-4 font-bold">{formatPrice(p.price)}</td>
                      <td className="py-3 px-4 text-emerald-600 font-semibold">
                        {p.discount_price ? formatPrice(p.discount_price) : '-'}
                      </td>
                      <td className="py-3 px-4">
                        {editingStockId === p.id ? (
                          <div className="flex items-center gap-1.5">
                            <input
                              type="number"
                              min={0}
                              step={1}
                              value={editingStockValue}
                              onChange={(e) => setEditingStockValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') void handleSaveStock(p);
                                if (e.key === 'Escape') {
                                  setEditingStockId(null);
                                  setEditingStockValue('');
                                }
                              }}
                              aria-label={`Stock quantity for ${p.name}`}
                              className="w-20 px-2 py-1 rounded-lg border border-primary bg-white text-xs font-bold text-ink focus:outline-hidden"
                              autoFocus
                            />
                            <button
                              type="button"
                              disabled={isSubmitting}
                              onClick={() => void handleSaveStock(p)}
                              className="px-2 py-1 rounded-lg bg-primary text-white text-[10px] font-bold hover:bg-primary-hover disabled:opacity-60"
                            >
                              {t('Save', 'সংরক্ষণ')}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingStockId(null);
                                setEditingStockValue('');
                              }}
                              className="px-2 py-1 rounded-lg border border-slate-200 text-slate-600 text-[10px] font-bold hover:bg-slate-100"
                            >
                              {t('Cancel', 'বাতিল')}
                            </button>
                          </div>
                        ) : (
                          <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                            p.stock_quantity > 10 ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                          }`}>
                            {p.stock_quantity} left
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            type="button"
                            disabled={isSubmitting}
                            onClick={() => {
                              setEditingStockId(p.id);
                              setEditingStockValue(String(p.stock_quantity));
                            }}
                            aria-label={`Edit stock for ${p.name}`}
                            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:text-primary hover:bg-slate-50 disabled:opacity-50"
                          >
                            <Edit className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={isSubmitting}
                            onClick={() => void handleDeactivateProduct(p.id)}
                            aria-label={`Deactivate ${p.name}`}
                            className="p-1.5 rounded-lg border border-rose-200 text-danger hover:bg-rose-50 disabled:opacity-50"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab: Order Fulfillment */}
      {activeTab === 'orders' && (
        <div className="bg-white rounded-3xl border border-border shadow-card overflow-hidden">
          <div className="p-5 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-sm text-ink">{t('Store Order Fulfillment Queue', 'অর্ডার প্যাকেজিং ও প্রস্তুতি')}</h3>
            <span className="text-xs text-muted">{sellerOrders.length} {t('active orders', 'টি সক্রিয় অর্ডার')}</span>
          </div>

          <div className="divide-y divide-slate-100">
            {sellerOrders.length === 0 ? (
              <div className="p-10 text-center text-xs text-muted">
                {isLoadingLive
                  ? t('Loading store orders...', 'অর্ডার লোড হচ্ছে...')
                  : t('No orders found for your store.', 'আপনার দোকানের কোনো অর্ডার পাওয়া যায়নি।')}
              </div>
            ) : (
              sellerOrders.map((order) => (
                <div key={order.id} className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-xs text-ink">{order.order_number}</span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-slate-100 text-slate-700">
                        {order.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {order.customer_name} ({order.customer_phone}) • {order.delivery_address.street || `${order.delivery_address.thana}, ${order.delivery_address.district}`}
                    </p>
                    <p className="text-xs font-semibold text-primary mt-1">
                      {order.items.length} items • Total: {formatPrice(order.total_amount)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {isLiveSeller ? (
                      <>
                        {order.status === 'pending' && (
                          <>
                            <button
                              type="button"
                              disabled={isSubmitting}
                              onClick={() => void handleLiveOrderTransition(order, 'confirmed')}
                              className="px-3.5 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover shadow-xs disabled:opacity-50"
                            >
                              {t('Confirm Order', 'অর্ডার নিশ্চিত করুন')}
                            </button>
                            <button
                              type="button"
                              disabled={isSubmitting}
                              onClick={() => void handleLiveOrderTransition(order, 'declined')}
                              className="px-3.5 py-2 rounded-xl bg-rose-100 text-rose-800 text-xs font-bold hover:bg-rose-200 disabled:opacity-50"
                            >
                              {t('Decline', 'বাতিল')}
                            </button>
                          </>
                        )}
                        {order.status === 'confirmed' && (
                          <button
                            type="button"
                            disabled={isSubmitting}
                            onClick={() => void handleLiveOrderTransition(order, 'preparing')}
                            className="px-3.5 py-2 rounded-xl bg-amber-500 text-white text-xs font-bold hover:bg-amber-600 shadow-xs disabled:opacity-50"
                          >
                            {t('Start Preparing', 'প্রস্তুতি শুরু করুন')}
                          </button>
                        )}
                      </>
                    ) : (
                      <>
                        {order.status === 'confirmed' && (
                          <button
                            type="button"
                            onClick={() => updateOrderStatus(order.order_number, 'processing')}
                            className="px-3.5 py-2 rounded-xl bg-amber-500 text-white text-xs font-bold hover:bg-amber-600 shadow-xs"
                          >
                            {t('Start Packing', 'প্যাকেজিং শুরু করুন')}
                          </button>
                        )}
                        {order.status === 'processing' && (
                          <button
                            type="button"
                            onClick={() => updateOrderStatus(order.order_number, 'shipped', { name: 'Kamal Hossain', phone: '+8801912998877' })}
                            className="px-3.5 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover shadow-xs"
                          >
                            {t('Hand to Rider', 'রাইডারের হাতে দিন')}
                          </button>
                        )}
                        {order.status === 'shipped' && (
                          <span className="text-xs font-bold text-emerald-600 flex items-center gap-1">
                            <CheckCircle2 className="w-4 h-4" />
                            <span>{t('Dispatched with Rider', 'রাইডারের কাছে হস্তান্তরিত')}</span>
                          </span>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab: Sponsored Products Advertising (Amazon Ads style) */}
      {activeTab === 'ads' && (
        <div className="bg-white rounded-3xl border border-border shadow-card p-6 space-y-6">
          <div className="flex items-center justify-between pb-4 border-b border-slate-100">
            <div>
              <h3 className="font-bold text-base text-ink flex items-center gap-2">
                <Megaphone className="w-5 h-5 text-accent" />
                <span>Sponsored Products Advertising Console</span>
              </h3>
              <p className="text-xs text-muted">Boost listing visibility on search results and category shelves</p>
            </div>

            <button
              onClick={() => setIsAdModalOpen(true)}
              className="neu-button px-4 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover flex items-center gap-1.5 shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span>Create Campaign</span>
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[11px] border-b">
                  <th className="py-3 px-4">Campaign Name</th>
                  <th className="py-3 px-4">Daily Budget</th>
                  <th className="py-3 px-4">Max CPC</th>
                  <th className="py-3 px-4">Impressions</th>
                  <th className="py-3 px-4">Clicks</th>
                  <th className="py-3 px-4">Spend</th>
                  <th className="py-3 px-4 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sponsoredCampaigns.map((camp) => (
                  <tr key={camp.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4 font-bold text-ink">{camp.campaign_name}</td>
                    <td className="py-3 px-4">৳{camp.daily_budget}/day</td>
                    <td className="py-3 px-4">৳{camp.cpc.toFixed(2)}</td>
                    <td className="py-3 px-4 font-semibold">{camp.impressions.toLocaleString()}</td>
                    <td className="py-3 px-4 font-semibold text-primary">{camp.clicks.toLocaleString()}</td>
                    <td className="py-3 px-4 font-bold">{formatPrice(camp.spend)}</td>
                    <td className="py-3 px-4 text-right">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 uppercase">
                        {camp.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create Ad Campaign Modal */}
      {isAdModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <form onSubmit={handleCreateAd} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="font-bold text-base text-ink">Launch Sponsored Product Ad</h3>
              <button type="button" onClick={() => setIsAdModalOpen(false)} className="text-slate-400 hover:text-ink">✕</button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Campaign Name *</label>
                <input
                  type="text"
                  required
                  value={adName}
                  onChange={(e) => setAdName(e.target.value)}
                  placeholder="e.g. Chinigura Rice Weekend Push"
                  className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                />
              </div>

              <div>
                <label className="block text-slate-600 font-semibold mb-1">Target Product *</label>
                <select
                  value={adProductId}
                  onChange={(e) => setAdProductId(Number(e.target.value))}
                  className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                >
                  {products.map(p => (
                    <option key={p.id} value={p.id}>{p.name} ({formatPrice(p.price)})</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Daily Budget (৳) *</label>
                  <input
                    type="number"
                    required
                    value={dailyBudget}
                    onChange={(e) => setDailyBudget(e.target.value)}
                    placeholder="500"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Max CPC Bid (৳) *</label>
                  <input
                    type="number"
                    step="0.5"
                    required
                    value={cpcBid}
                    onChange={(e) => setCpcBid(e.target.value)}
                    placeholder="3.50"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t">
              <button
                type="button"
                onClick={() => setIsAdModalOpen(false)}
                className="px-4 py-2 rounded-xl border text-xs"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-5 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover"
              >
                Launch Ad
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Add Product Modal */}
      {isAddModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <form onSubmit={handleCreateProduct} className="bg-white rounded-3xl max-w-lg w-full p-6 sm:p-8 space-y-4 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="font-bold text-base text-ink">
                {t('Add New Haat Product Listing', 'নতুন পণ্য তালিকাভুক্ত করুন')}
              </h3>
              <button
                type="button"
                onClick={() => setIsAddModalOpen(false)}
                className="text-slate-400 hover:text-ink text-xs font-bold"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Product Title (English) *</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Fresh Dinajpur Lychees 100pcs"
                  className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                />
              </div>

              <div>
                <label className="block text-slate-600 font-semibold mb-1">Product Title (বাংলা)</label>
                <input
                  type="text"
                  value={nameBn}
                  onChange={(e) => setNameBn(e.target.value)}
                  placeholder="e.g. দিনাজপুরের রসালো লিচু ১০০ পিস"
                  className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Category *</label>
                  <select
                    value={categorySlug}
                    onChange={(e) => setCategorySlug(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  >
                    {categories.map(c => (
                      <option key={c.id} value={c.slug}>{c.name}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Unit / Package *</label>
                  <input
                    type="text"
                    required
                    value={unit}
                    onChange={(e) => setUnit(e.target.value)}
                    placeholder="e.g. 1 kg, 500g, 100 pcs"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Regular Price (৳) *</label>
                  <input
                    type="number"
                    required
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                    placeholder="850"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Discount Price (৳)</label>
                  <input
                    type="number"
                    value={discountPrice}
                    onChange={(e) => setDiscountPrice(e.target.value)}
                    placeholder="750"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Stock Qty *</label>
                  <input
                    type="number"
                    required
                    value={stock}
                    onChange={(e) => setStock(e.target.value)}
                    placeholder="50"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-600 font-semibold mb-1">Image URL</label>
                <input
                  type="url"
                  value={image}
                  onChange={(e) => setImage(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50"
                />
              </div>

              <label className="flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={isHalal}
                  onChange={(e) => setIsHalal(e.target.checked)}
                  className="accent-primary"
                />
                <span>Seller declares halal (verification not connected)</span>
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t">
              <button
                type="button"
                onClick={() => setIsAddModalOpen(false)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-5 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover shadow-sm"
              >
                Publish Listing
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
