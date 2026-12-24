export default function Toolbar({
  search,
  onSearch,
  onExpandAll,
  onCollapseAll,
  onReset,
  user,
  onLogout,
}) {
  return (
    <div className="toolbar">
      <h1>Malipo KG Explorer</h1>

      <button onClick={onExpandAll}>Expand all</button>
      <button className="ghost" onClick={onCollapseAll}>
        Collapse
      </button>
      <button className="ghost" onClick={onReset}>
        Reset
      </button>

      <input
        type="search"
        placeholder="Search tenants, payees, items…"
        value={search}
        onChange={(e) => onSearch(e.target.value)}
      />

      {user && (
        <div className="toolbar-user">
          <span className="who">{user.email}</span>
          <button className="ghost" onClick={onLogout}>
            Log out
          </button>
        </div>
      )}
    </div>
  );
}
