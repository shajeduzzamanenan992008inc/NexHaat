import React, { useCallback, useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { Order, Product } from '../types';
import {
  AdminDashboardStats,
  AdminPaymentSummary,
  AdminSellerApplication,
  fetchAdminDashboard,
  fetchAdminOrders,
  fetchAdminPayments,
  fetchAdminProducts,
  fetchAdminSellers,
  MarketplaceApiError,
  moderateAdminProduct,
  reviewAdminSeller,
} from '../lib/marketplaceApi';
import {
  Shield, Check, X, Activity, AlertCircle, Percent, RefreshCw, Search, Store, CreditCard,
} from 'lucide-react';
import { SearchAnalyticsDashboard } from '../components/SearchAnalyticsDashboard';

export const AdminPortalPage: React.FC = () => {
  const {
    flaskUser,
    products,
    orders,
    categories,
    approveProduct,
    formatPrice,
    showToast,
    t,
  } = useApp();

  const isLiveAdmin = flaskUser?.role === 'admin' || flaskUser?.role === 'super_admin';

  const [activeTab, setActiveTab] = useState<
    'search-trends' | 'moderation' | 'sellers' | 'payments' | 'categories' | 'warehouses' | 'commissions' | 'audit'
  >('search-trends');

  // Live Flask admin state
  const [liveStats, setLiveStats] = useState<AdminDashboardStats | null>(null);
  const [liveProducts, setLiveProducts] = useState<Product[]>([]);
  const [liveSellers, setLiveSellers] = useState<AdminSellerApplication[]>([]);
  const [liveOrders, setLiveOrders] = useState<Order[]>([]);
  const [livePayments, setLivePayments] = useState<AdminPaymentSummary[]>([]);
  const [isLoadingLive, setIsLoadingLive] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  const formatApiError = useCallback((error: unknown, fallback: string): string => {
    if (error instanceof MarketplaceApiError) {
      if (error.status === 401) {
        return t('Your admin session has expired. Please sign in again.', 'আপনার অ্যাডমিন সেশনের মেয়াদ শেষ হয়েছে। আবার সাইন ইন করুন।');
      }
      if (error.status === 403) {
        return t('Administrator permissions are required.', 'অ্যাডমিনিস্ট্রেটর অনুমতি প্রয়োজন।');
      }
      return error.message || fallback;
    }
    return fallback;
  }, [t]);

  const loadLiveAdminData = useCallback(async () => {
    if (!isLiveAdmin) return;
    setIsLoadingLive(true);
    setLiveError(null);
    try {
      const [stats, prodResult, sellers, fetchedOrders, payments] = await Promise.all([
        fetchAdminDashboard(),
        fetchAdminProducts(categories, 1, 50),
        fetchAdminSellers(1, 50),
        fetchAdminOrders(1, 50),
        fetchAdminPayments(),
      ]);
      setLiveStats(stats);
      setLiveProducts(prodResult.products);
      setLiveSellers(sellers);
      setLiveOrders(fetchedOrders);
      setLivePayments(payments);
    } catch (error) {
      setLiveError(formatApiError(error, t('Failed to load admin operations data.', 'অ্যাডমিন অপারেশন তথ্য লোড করা যায়নি।')));
    } finally {
      setIsLoadingLive(false);
    }
  }, [isLiveAdmin, categories, formatApiError, t]);

  useEffect(() => {
    void loadLiveAdminData();
  }, [loadLiveAdminData]);

  const displayedProducts = isLiveAdmin ? liveProducts : products;
  const displayedOrders = isLiveAdmin ? liveOrders : orders;
  const totalGMV = displayedOrders.reduce((sum, ord) => sum + ord.total_amount, 0);

  const warehouses = [
    { id: 'wh-1', name: 'Karwan Bazar Central Fulfillment Hub', location: 'Dhaka', capacity: '88% Full', activeStaff: 28, dispatchTime: '18 mins' },
    { id: 'wh-2', name: 'Mirpur Express Station', location: 'Dhaka', capacity: '62% Full', activeStaff: 14, dispatchTime: '12 mins' },
    { id: 'wh-3', name: 'Uttara Hyper-Local Depo', location: 'Dhaka', capacity: '71% Full', activeStaff: 16, dispatchTime: '15 mins' },
    { id: 'wh-4', name: 'Khatunganj Commercial Depot', location: 'Chittagong', capacity: '54% Full', activeStaff: 22, dispatchTime: '24 mins' },
  ];

  const [commissions, setCommissions] = useState([
    { category: 'Fruits & Vegetables', rate: 4.5 },
    { category: 'Meat & Seafood', rate: 5.0 },
    { category: 'Rice, Grains & Pasta', rate: 3.5 },
    { category: 'Dairy & Eggs', rate: 4.0 },
    { category: 'Electronics & Gadgets', rate: 8.5 },
    { category: 'Fashion & Handloom', rate: 10.0 },
  ]);
  const [editingCommissionIdx, setEditingCommissionIdx] = useState<number | null>(null);
  const [editingCommissionValue, setEditingCommissionValue] = useState<string>('');

  const auditEvents = [
    { id: 1, action: 'Order Placed', details: 'Preview sample event (live audit log resides in Flask /admin)', time: 'Sample' },
  ];

  const handleModerateProduct = async (productId: number, approve: boolean) => {
    if (!isLiveAdmin) {
      approveProduct(productId, approve);
      return;
    }
    setIsMutating(true);
    try {
      await moderateAdminProduct(productId, approve ? 'approved' : 'rejected');
      showToast(approve ? 'Product approved on server.' : 'Product rejected on server.', approve ? 'success' : 'info');
      await loadLiveAdminData();
    } catch (error) {
      showToast(formatApiError(error, 'Product moderation failed.'), 'error');
    } finally {
      setIsMutating(false);
    }
  };

  const handleReviewSeller = async (profileId: number, decision: 'approved' | 'rejected') => {
    setIsMutating(true);
    try {
      await reviewAdminSeller(profileId, decision);
      showToast(`Seller application ${decision}.`, decision === 'approved' ? 'success' : 'info');
      await loadLiveAdminData();
    } catch (error) {
      showToast(formatApiError(error, 'Seller review failed.'), 'error');
    } finally {
      setIsMutating(false);
    }
  };

  const handleUpdateCommission = (idx: number, rawValue: string) => {
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > 50) {
      showToast('Enter a commission rate between 0% and 50%.', 'warning');
      return;
    }
    setCommissions((prev) => prev.map((entry, i) => (i === idx ? { ...entry, rate: Number(parsed.toFixed(2)) } : entry)));
    setEditingCommissionIdx(null);
    setEditingCommissionValue('');
    showToast('Commission rate updated in local preview only (not persisted to backend).', 'info');
  };

  return (
    <div className="space-y-8 pb-16">
      {!isLiveAdmin && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
          <div>
            <strong className="font-bold">Preview Mode (Not Connected to Live Backend)</strong>{' '}
            <span>Sign in with an Administrator account on Flask to view live marketplace metrics, moderate products, review sellers, and inspect payments.</span>
          </div>
        </div>
      )}

      {isLiveAdmin && liveError && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <span>{liveError}</span>
          </div>
          <button
            type="button"
            onClick={() => void loadLiveAdminData()}
            className="px-3 py-1.5 rounded-xl bg-rose-600 text-white font-bold hover:bg-rose-700 inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Header */}
      <div className="p-6 sm:p-8 rounded-3xl bg-slate-900 text-white shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-rose-500/20 text-rose-300 font-bold text-xs mb-2">
            <Shield className="w-4 h-4" />
            <span>{isLiveAdmin ? t('CONNECTED SUPER ADMIN HUB', 'সংযুক্ত সুপার অ্যাডমিন হাব') : t('SUPER ADMIN HUB (PREVIEW)', 'সুপার অ্যাডমিন হাব (প্রিভিউ)')}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-white">
            NexHaat Platform Operations Control
          </h1>
          <p className="text-xs sm:text-sm text-slate-300 mt-1">
            {isLiveAdmin
              ? `Connected to Flask Admin API as ${flaskUser.email}`
              : 'Governance preview — live moderation and payments require Flask admin authentication'}
          </p>
        </div>

        {isLiveAdmin ? (
          <button
            type="button"
            onClick={() => void loadLiveAdminData()}
            disabled={isLoadingLive}
            className="px-4 py-2 rounded-2xl bg-slate-800 text-xs font-bold text-slate-100 border border-slate-700 flex items-center gap-2 hover:bg-slate-700 disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingLive ? 'animate-spin' : ''}`} />
            <span>Refresh Data</span>
          </button>
        ) : (
          <div className="px-4 py-2 rounded-2xl bg-slate-800 text-xs font-bold text-amber-300 border border-slate-700">
            Preview Workspace
          </div>
        )}
      </div>

      {/* High-level KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <span className="text-xs text-muted block mb-1">{isLiveAdmin ? 'Loaded Orders GMV' : 'Preview Orders GMV'}</span>
          <p className="text-xl sm:text-2xl font-black text-ink">{formatPrice(totalGMV)}</p>
          <span className="text-[11px] text-slate-500 font-bold mt-1 block">{displayedOrders.length} orders loaded</span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <span className="text-xs text-muted block mb-1">{isLiveAdmin ? 'Total Registered Users' : 'Pending Review Queue'}</span>
          <p className="text-xl sm:text-2xl font-black text-amber-500">
            {isLiveAdmin ? (liveStats?.users ?? 0) : displayedProducts.filter((p) => p.moderation_status === 'pending').length}
          </p>
          <span className="text-[11px] text-primary font-bold mt-1 block">
            {isLiveAdmin ? `${liveStats?.customers ?? 0} customers` : 'Preview catalog'}
          </span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <span className="text-xs text-muted block mb-1">Total Orders</span>
          <p className="text-xl sm:text-2xl font-black text-ink">{isLiveAdmin ? (liveStats?.orders ?? 0) : orders.length}</p>
          <span className="text-[11px] text-slate-500 mt-1 block">
            {isLiveAdmin ? `${liveStats?.pending_orders ?? 0} pending` : 'Local preview'}
          </span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-border shadow-xs">
          <span className="text-xs text-muted block mb-1">{isLiveAdmin ? 'Sellers & Pending Queue' : 'Active Categories'}</span>
          <p className="text-xl sm:text-2xl font-black text-ink">{isLiveAdmin ? (liveStats?.sellers ?? 0) : categories.length}</p>
          <span className="text-[11px] text-emerald-600 font-bold mt-1 block">
            {isLiveAdmin ? `${liveStats?.pending_sellers ?? 0} seller apps • ${liveStats?.pending_products ?? 0} products` : 'Preview taxonomy'}
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-border pb-2 overflow-x-auto">
        <button
          onClick={() => setActiveTab('search-trends')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 flex items-center gap-1.5 ${
            activeTab === 'search-trends' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          <Search className="w-3.5 h-3.5" />
          <span>User Search Trends</span>
        </button>

        <button
          onClick={() => setActiveTab('moderation')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'moderation' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          Catalog Review ({displayedProducts.length})
        </button>

        {isLiveAdmin && (
          <button
            onClick={() => setActiveTab('sellers')}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 flex items-center gap-1.5 ${
              activeTab === 'sellers' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            <Store className="w-3.5 h-3.5" />
            <span>Sellers ({liveSellers.length})</span>
          </button>
        )}

        {isLiveAdmin && (
          <button
            onClick={() => setActiveTab('payments')}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 flex items-center gap-1.5 ${
              activeTab === 'payments' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            <CreditCard className="w-3.5 h-3.5" />
            <span>Payments ({livePayments.length})</span>
          </button>
        )}

        <button
          onClick={() => setActiveTab('warehouses')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'warehouses' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          Fulfillment Hubs ({warehouses.length})
        </button>

        <button
          onClick={() => setActiveTab('commissions')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'commissions' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          Commission Rates (Preview)
        </button>

        <button
          onClick={() => setActiveTab('categories')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'categories' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          Categories ({categories.length})
        </button>

        <button
          onClick={() => setActiveTab('audit')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all shrink-0 ${
            activeTab === 'audit' ? 'bg-primary text-white shadow-xs' : 'bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          Audit Trail
        </button>
      </div>

      {/* Tab: Search Trends & Keyword Analytics Dashboard */}
      {activeTab === 'search-trends' && (
        <SearchAnalyticsDashboard />
      )}

      {/* Tab: Catalog Moderation */}
      {activeTab === 'moderation' && (
        <div className="bg-white rounded-3xl border border-border shadow-card overflow-hidden">
          <div className="p-5 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h3 className="font-bold text-sm text-ink">Merchant Listings Review Queue</h3>
              <p className="text-xs text-muted">Verify food safety standards, accurate descriptions, and pricing</p>
            </div>
          </div>

          <div className="divide-y divide-slate-100">
            {displayedProducts.length === 0 ? (
              <div className="p-10 text-center text-xs text-muted">No products found in the review queue.</div>
            ) : (
              displayedProducts.map((p) => (
                <div key={p.id} className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    {p.image ? (
                      <img src={p.image} alt={p.name} className="w-12 h-12 rounded-xl object-cover bg-slate-50 shrink-0" />
                    ) : (
                      <div className="w-12 h-12 rounded-xl bg-slate-100 shrink-0" />
                    )}
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-xs text-ink">{p.name}</span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          p.moderation_status === 'approved'
                            ? 'bg-emerald-100 text-emerald-800'
                            : p.moderation_status === 'rejected'
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-amber-100 text-amber-800'
                        }`}>
                          {p.moderation_status || 'approved'}
                        </span>
                      </div>
                      <p className="text-[11px] text-muted">
                        SKU: <strong className="font-mono">{p.sku || '-'}</strong> • Seller: <strong>{p.seller_name || `#${p.seller_id}`}</strong> • Price: {formatPrice(p.price)}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={isMutating || (isLiveAdmin && p.moderation_status !== 'pending')}
                      onClick={() => void handleModerateProduct(p.id, true)}
                      className="px-3.5 py-1.5 rounded-xl bg-emerald-100 hover:bg-emerald-200 text-emerald-800 text-xs font-bold flex items-center gap-1 disabled:opacity-50"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Approve</span>
                    </button>
                    <button
                      type="button"
                      disabled={isMutating || (isLiveAdmin && p.moderation_status !== 'pending')}
                      onClick={() => void handleModerateProduct(p.id, false)}
                      className="px-3.5 py-1.5 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-800 text-xs font-bold flex items-center gap-1 disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab: Seller Applications (Live Flask Admin) */}
      {activeTab === 'sellers' && isLiveAdmin && (
        <div className="bg-white rounded-3xl border border-border shadow-card overflow-hidden">
          <div className="p-5 border-b border-slate-100">
            <h3 className="font-bold text-sm text-ink">Seller Applications</h3>
            <p className="text-xs text-muted">Backed directly by Flask GET/PATCH /api/v1/admin/sellers</p>
          </div>
          <div className="divide-y divide-slate-100">
            {liveSellers.length === 0 ? (
              <div className="p-10 text-center text-xs text-muted">No seller applications found.</div>
            ) : (
              liveSellers.map((seller) => (
                <div key={seller.id} className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-ink">{seller.store_name}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        seller.approval_status === 'approved'
                          ? 'bg-emerald-100 text-emerald-800'
                          : seller.approval_status === 'rejected'
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-amber-100 text-amber-800'
                      }`}>
                        {seller.approval_status}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted">{seller.contact_name} • {seller.email}</p>
                  </div>
                  {seller.approval_status === 'pending' && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={isMutating}
                        onClick={() => void handleReviewSeller(seller.id, 'approved')}
                        className="px-3.5 py-1.5 rounded-xl bg-emerald-100 hover:bg-emerald-200 text-emerald-800 text-xs font-bold disabled:opacity-50"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={isMutating}
                        onClick={() => void handleReviewSeller(seller.id, 'rejected')}
                        className="px-3.5 py-1.5 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-800 text-xs font-bold disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab: Payments (Live Flask Admin) */}
      {activeTab === 'payments' && isLiveAdmin && (
        <div className="bg-white rounded-3xl border border-border shadow-card overflow-hidden">
          <div className="p-5 border-b border-slate-100">
            <h3 className="font-bold text-sm text-ink">Payment Records & Refunds</h3>
            <p className="text-xs text-muted">Backed directly by Flask GET /api/v1/admin/payments</p>
          </div>
          <div className="divide-y divide-slate-100">
            {livePayments.length === 0 ? (
              <div className="p-10 text-center text-xs text-muted">No online payment records found.</div>
            ) : (
              livePayments.map((payment) => (
                <div key={payment.id} className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-ink">{payment.checkout_group}</span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-700 uppercase">
                        {payment.status}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted mt-0.5">
                      {payment.amount} {payment.currency} • {payment.attempts.length} attempts • {payment.refunds.length} refunds
                    </p>
                  </div>
                  <span className="text-[11px] text-slate-500">{payment.created_at}</span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab: Fulfillment Warehouses */}
      {activeTab === 'warehouses' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {warehouses.map(wh => (
            <div key={wh.id} className="p-5 rounded-3xl bg-white border border-border shadow-card space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <h4 className="font-bold text-sm text-ink">{wh.name}</h4>
                  <p className="text-xs text-muted">{wh.location} Region</p>
                </div>
                <span className="px-2.5 py-1 rounded-lg text-xs font-bold bg-primary-light text-primary">
                  {wh.capacity}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 pt-2 border-t border-slate-100">
                <div>Active Staff: <strong>{wh.activeStaff}</strong></div>
                <div>Avg Dispatch: <strong>{wh.dispatchTime}</strong></div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Tab: Commissions */}
      {activeTab === 'commissions' && (
        <div className="bg-white rounded-3xl border border-border shadow-card p-6 space-y-4">
          <h3 className="font-bold text-sm text-ink flex items-center gap-2">
            <Percent className="w-4 h-4 text-primary" />
            <span>Marketplace Seller Commission Matrix</span>
          </h3>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 text-slate-500 border-b">
                  <th className="py-2.5 px-3">Product Category</th>
                  <th className="py-2.5 px-3">Platform Commission Rate</th>
                  <th className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {commissions.map((comm, idx) => (
                  <tr key={comm.category}>
                    <td className="py-2.5 px-3 font-bold text-ink">{comm.category}</td>
                    <td className="py-2.5 px-3 font-semibold text-primary">
                      {editingCommissionIdx === idx ? (
                        <div className="flex items-center gap-1.5">
                          <input
                            type="number"
                            min={0}
                            max={50}
                            step={0.1}
                            value={editingCommissionValue}
                            onChange={(e) => setEditingCommissionValue(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') handleUpdateCommission(idx, editingCommissionValue);
                              if (e.key === 'Escape') {
                                setEditingCommissionIdx(null);
                                setEditingCommissionValue('');
                              }
                            }}
                            aria-label={`Commission rate for ${comm.category}`}
                            className="w-20 px-2 py-1 rounded-lg border border-primary bg-white text-xs font-bold text-ink focus:outline-hidden"
                            autoFocus
                          />
                          <span className="text-slate-500">%</span>
                        </div>
                      ) : (
                        `${comm.rate}%`
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {editingCommissionIdx === idx ? (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleUpdateCommission(idx, editingCommissionValue)}
                            className="px-2.5 py-1 rounded-lg bg-primary text-white text-[11px] font-bold hover:bg-primary-hover"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingCommissionIdx(null);
                              setEditingCommissionValue('');
                            }}
                            className="px-2.5 py-1 rounded-lg border border-slate-200 text-slate-600 text-[11px] font-bold hover:bg-slate-100"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingCommissionIdx(idx);
                            setEditingCommissionValue(String(comm.rate));
                          }}
                          className="text-xs text-primary font-bold hover:underline"
                        >
                          Adjust Rate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab: Categories */}
      {activeTab === 'categories' && (
        <div className="bg-white rounded-3xl border border-border shadow-card p-6 space-y-6">
          <h3 className="font-bold text-sm text-ink">Marketplace Taxonomy</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {categories.map((c) => (
              <div key={c.id} className="p-3.5 rounded-2xl bg-slate-50 border border-slate-100 flex items-center justify-between text-xs">
                <div>
                  <strong className="text-ink">{c.name}</strong>
                  <p className="text-[11px] text-slate-500 font-mono">slug: {c.slug}</p>
                </div>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-100 text-primary">
                  Active
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Tab: Audit Log */}
      {activeTab === 'audit' && (
        <div className="bg-white rounded-3xl border border-border shadow-card p-6 space-y-4">
          <h3 className="font-bold text-sm text-ink flex items-center gap-2">
            <Activity className="w-4 h-4 text-primary" />
            <span>Real-Time Audit & Security Event Stream</span>
          </h3>

          <div className="divide-y divide-slate-100">
            {auditEvents.map((evt) => (
              <div key={evt.id} className="py-3 flex items-center justify-between gap-4 text-xs">
                <div>
                  <span className="font-bold text-ink mr-2">{evt.action}</span>
                  <span className="text-slate-600">{evt.details}</span>
                </div>
                <span className="text-[11px] text-slate-400 shrink-0">{evt.time}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
