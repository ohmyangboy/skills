ObjC.import('Foundation');

function readJSON(path) {
  const value = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
  if (!value) throw new Error('Cannot read request JSON');
  return JSON.parse(ObjC.unwrap(value));
}

function run(argv) {
  try {
    const op = readJSON(argv[0]);
    const app = Application('Notes');
    const accounts = app.accounts();
    const accountIds = accounts.map(a => a.id());
    const deletedNames = ['Recently Deleted', '最近删除'];

    function isDeleted(info) { return deletedNames.indexOf(info.path[0]) !== -1; }

    function ancestry(object) {
      const path = [];
      let shared = false;
      for (let i = 0; i < 40; i++) {
        const id = object.id();
        if (accountIds.indexOf(id) !== -1) return {accountId: id, path: path, shared: shared};
        path.unshift(object.name());
        shared = shared || object.shared();
        object = object.container();
      }
      throw new Error('Could not resolve account ancestry');
    }

    let selectionCache;
    function selectedIds() {
      if (selectionCache === undefined) selectionCache = app.selection().map(n => n.id());
      return selectionCache;
    }

    function metadata(n, attachments = false) {
      const parent = n.container();
      const info = ancestry(parent);
      const result = {
        id: n.id(), title: n.name(), accountId: info.accountId,
        folderId: parent.id(), folderPath: info.path,
        created: n.creationDate().toISOString(), modified: n.modificationDate().toISOString(),
        locked: n.passwordProtected(), shared: n.shared() || info.shared,
        deleted: isDeleted(info)
      };
      try { result.selected = selectedIds().indexOf(result.id) !== -1; }
      catch (e) { result.selected = null; }
      if (attachments) try {
        const seen = {};
        result.attachments = n.attachments().map(a => ({
          id: a.id(), name: a.name(), contentIdentifier: a.contentIdentifier()
        })).filter(a => { if (seen[a.id]) return false; seen[a.id] = true; return true; });
      } catch (e) { result.attachmentsUnavailable = true; }
      return result;
    }

    function fullNote(n) {
      const result = metadata(n, true);
      if (!result.locked) { result.html = n.body(); result.plaintext = n.plaintext(); }
      return result;
    }

    function account() {
      if (!op.accountId) throw new Error('accountId is required; list accounts first');
      const matches = accounts.filter(a => a.id() === op.accountId);
      if (matches.length !== 1) throw new Error('Account ID is unavailable');
      return matches[0];
    }

    function note() {
      account();
      if (!op.id) throw new Error('Note ID is required');
      const n = app.notes.byId(op.id);
      if (n.id() !== op.id || ancestry(n.container()).accountId !== op.accountId)
        throw new Error('Note identity or account mismatch');
      return n;
    }

    function folderById(id, writable) {
      const a = account();
      const f = id ? app.folders.byId(id) : a.defaultFolder();
      const info = ancestry(f);
      if ((id && f.id() !== id) || info.accountId !== op.accountId)
        throw new Error('Folder identity or account mismatch');
      if (writable && (info.shared || isDeleted(info))) throw new Error('Refusing to write to a shared/deleted folder');
      return f;
    }

    function guard(n) {
      const live = fullNote(n);
      if (live.locked || live.shared || live.deleted) throw new Error('Refusing to change a locked/shared/deleted note');
      if (!op.backupPath || typeof op.expectedBody !== 'string' || !op.expectedModified || !op.expectedFolderId)
        throw new Error('Existing-note writes require a backed-up snapshot');
      if (live.modified !== op.expectedModified || live.html !== op.expectedBody || live.folderId !== op.expectedFolderId)
        throw new Error('CONFLICT: note changed since snapshot; no write performed');
      if (live.selected !== false && op.allowSelected !== true)
        throw new Error('Note is selected, or selection cannot be checked. Wait for editing to finish before writing');
      return live;
    }

    let result;
    switch (op.action) {
      case 'accounts':
        result = accounts.map(a => ({id: a.id(), name: a.name(), upgraded: a.upgraded(), defaultFolderId: a.defaultFolder().id()}));
        break;
      case 'selection':
        result = app.selection().map(n => metadata(n));
        break;
      case 'folders': {
        account();
        const folders = [], unreadable = [];
        for (const f of app.folders()) {
          try {
            const info = ancestry(f);
            if (info.accountId === op.accountId) folders.push({id: f.id(), name: f.name(), accountId: info.accountId,
              parentId: f.container().id(), path: info.path, shared: info.shared, deleted: isDeleted(info)});
          } catch (e) { unreadable.push(String(e)); }
        }
        result = {folders: folders, unreadable: unreadable};
        break;
      }
      case 'list': {
        const a = account();
        const pool = op.folderId ? folderById(op.folderId, false).notes() : a.notes();
        const limit = op.limit === undefined ? 50 : Number(op.limit);
        if (!Number.isInteger(limit) || limit < 1 || limit > 500) throw new Error('limit must be 1..500');
        const query = String(op.query || '').toLowerCase();
        const notes = [], unreadable = [];
        let truncated = false;
        for (const n of pool) {
          try {
            if (op.folderId && n.container().id() !== op.folderId) continue;
            let matches = !query || n.name().toLowerCase().indexOf(query) !== -1;
            if (!matches && op.searchBody && !n.passwordProtected()) matches = n.plaintext().toLowerCase().indexOf(query) !== -1;
            if (!matches) continue;
            const item = metadata(n);
            if (item.deleted && op.includeDeleted !== true) continue;
            if (notes.length >= limit) { truncated = true; break; }
            notes.push(item);
          } catch (e) { unreadable.push(String(e)); }
        }
        result = {notes: notes, unreadable: unreadable, truncated: truncated};
        break;
      }
      case 'get': result = fullNote(note()); break;
      case 'show': {
        const n = note();
        app.activate();
        app.show(n);
        result = metadata(n);
        break;
      }
      case 'ensureFolder': {
        let parent = account();
        if (!Array.isArray(op.path) || !op.path.length || op.path.some(p => typeof p !== 'string' || !p.trim()))
          throw new Error('path must be a nonempty array of folder names');
        for (const name of op.path) {
          const candidates = parent.folders().filter(f => {
            try { return f.name() === name && f.container().id() === parent.id(); }
            catch (e) { return false; }
          });
          if (candidates.length > 1) throw new Error('Ambiguous folder name under the same parent');
          parent = candidates[0] || app.make({new: 'folder', at: parent, withProperties: {name: name}});
          if (parent.shared() || isDeleted(ancestry(parent))) throw new Error('Refusing to create inside a shared/deleted folder');
        }
        result = {id: parent.id(), name: parent.name(), accountId: op.accountId, path: op.path};
        break;
      }
      case 'create': {
        const f = folderById(op.folderId, true);
        if (typeof op.title !== 'string' || !op.title.trim() || typeof op.html !== 'string')
          throw new Error('create requires title and HTML content');
        if (f.notes().some(n => n.container().id() === f.id() && n.name() === op.title))
          throw new Error('A same-title note already exists in this folder; resolve identity first');
        // The first paragraph is already the title. Setting name as well can
        // prepend a second title; never feed the title through both properties.
        result = fullNote(app.make({new: 'note', at: f, withProperties: {body: op.html}}));
        break;
      }
      case 'update': {
        const n = note();
        const live = guard(n);
        if (typeof op.html !== 'string') throw new Error('HTML content is required');
        if (live.attachmentsUnavailable || live.attachments.length || /<\s*(img|object|table|input|audio|video|canvas|svg|embed)\b|checklist|Apple-dash-list/i.test(live.html))
          throw new Error('Complex native content cannot be safely replaced; use the native editor for a scoped edit');
        if (!op.markdownRendered && /<\s*(ul|ol|li)\b/i.test(live.html))
          throw new Error('Ordinary lists require the Markdown path');
        n.body = op.html;
        result = fullNote(n);
        break;
      }
      case 'move': {
        const n = note();
        const destination = folderById(op.targetFolderId, true);
        if (!op.targetFolderId) throw new Error('targetFolderId is required');
        guard(n);
        app.move(n, {to: destination});
        result = fullNote(n);
        break;
      }
      case 'attach': {
        const n = note();
        if (!account().upgraded()) throw new Error('Native file insertion requires an upgraded Notes account');
        if (!op.file) throw new Error('Attachment file is required');
        guard(n);
        const attachment = app.make({new: 'attachment', at: n, withData: Path(op.file)});
        result = fullNote(n);
        result.submittedAttachment = {source: op.file};
        try { result.submittedAttachment.id = attachment.id(); result.submittedAttachment.name = attachment.name(); }
        catch (e) { result.submittedAttachment.resolverUnavailable = true; }
        break;
      }
      case 'exportAttachment': {
        const n = note();
        if (!op.attachmentId || !op.file) throw new Error('attachmentId and file are required');
        const attachment = app.attachments.byId(op.attachmentId);
        if (attachment.id() !== op.attachmentId || attachment.container().id() !== n.id())
          throw new Error('Attachment identity or parent-note mismatch');
        if (n.passwordProtected()) throw new Error('Unlock in Notes yourself before exporting');
        app.save(attachment, {in: Path(op.file)});
        result = {id: attachment.id(), noteId: n.id(), file: op.file, name: attachment.name()};
        break;
      }
      default: throw new Error('Unsupported action: ' + op.action);
    }
    return JSON.stringify({ok: true, result: result});
  } catch (e) { return JSON.stringify({ok: false, error: String(e)}); }
}
