# AccuKnox Django Trainee assignment

Answers to the Django Trainee problem statement: three questions about Django
signals, and a `Rectangle` class with a custom iteration order.

Everything here runs. Each answer below is followed by the real output of the
command that proves it, run on Django 5.2 with Python 3.10.

Author: Saiteja Maddipatla

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py q1_sync
python manage.py q2_thread
python manage.py q3_transaction
python manage.py q4_rectangle
python manage.py test
```

## Layout

```
accuknox_assignment/      project settings, urls, wsgi/asgi
proofs/models.py          Widget (the signal sender), SignalLog (audit trail)
proofs/signals.py         audit_widget_save, connected to Widget.post_save in apps.py
proofs/rectangle.py       Rectangle class
proofs/management/commands/
    q1_sync.py            proof for question 1
    q2_thread.py          proof for question 2
    q3_transaction.py     proof for question 3
    q4_rectangle.py       Rectangle demo
proofs/tests.py           tests for all four answers
```

The signal under test is a real one wired in the app config, not something
invented for a demo: `proofs/signals.py` connects `audit_widget_save` to
`Widget.post_save`, and every `Widget` save writes a `SignalLog` row recording
the thread it ran on and whether it was inside a transaction. The management
commands connect their own probe receivers next to it, with a `dispatch_uid`
so nothing is registered twice.

## Question 1: by default, are Django signals executed synchronously or asynchronously?

**Answer: synchronously.** `send()` calls every receiver inline, one after
another, and returns only when they have all finished.

The proof does two independent things:

1. A `post_save` receiver that sleeps for 2 seconds. If the dispatch were
   asynchronous, `widget.save()` would return immediately. It takes 2 seconds.
2. A receiver that raises. The exception comes back out of the caller's
   `save()` call. An asynchronous dispatch could not deliver it there, because
   the caller would already have moved on.

```python
post_save.connect(slow_receiver, sender=Widget, dispatch_uid="q1.slow")
_t0 = time.perf_counter()
widget = Widget(name="q1-proof")
widget.save()                       # blocks for ~2s, the receiver's sleep
print(f"save() returned after {time.perf_counter() - _t0:.3f}s")
```

Output of `python manage.py q1_sync`:

```
Q1: are Django signals synchronous or asynchronous by default?

Proof 1: time widget.save() while a post_save receiver sleeps 2s
  [caller]   about to call widget.save() at + 0.000s
  [receiver] start   at + 0.007s on thread MainThread
  [receiver] finish  at + 2.007s
  [caller]   save() returned after 2.007s

  If the dispatch were asynchronous, save() would have returned at
  once and the receiver would still be sleeping. It returned only
  after ~2s, once the receiver was done.

Proof 2: let a post_save receiver raise and see whether the caller sees it
  [receiver] raising RuntimeError at + 0.004s
  [caller]   save() raised RuntimeError: receiver failed on purpose at + 0.004s

  The receiver's exception travelled back into the caller's save()
  call. An asynchronous dispatch could not do that, because the
  caller would already have moved on.

Answer: Django signals are synchronous by default.
```

## Question 2: do Django signals run in the same thread as the caller?

**Answer: yes.** `send()` is a plain function call, so receivers run on the
thread that called `save()`.

The proof compares `threading.get_ident()` and the thread name on both sides,
and has the receiver read a value the caller stored in a `threading.local()`.
Thread-local state is only visible on the thread that set it. It then repeats
the save from a worker thread, and the receiver follows that thread.

```python
caller_state = threading.local()
caller_state.marker = "set-by-main"
Widget(name="q2-main").save()       # receiver reads caller_state.marker
```

Output of `python manage.py q2_thread`:

```
Q2: do Django signals run in the same thread as the caller?

Proof 1: save from the main thread
  [caller]   thread ident=140667748192704 name=MainThread
  [receiver] thread ident=140667748192704 name=MainThread
  [receiver] read the caller's threading.local() marker: 'set-by-main'
  same thread ident: True
  receiver saw the caller's thread-local value: True

Proof 2: save from a worker thread
  [caller]   thread ident=140667713328704 name=Worker-1
  [receiver] thread ident=140667713328704 name=Worker-1
  same thread ident: True
  main thread ident: 140667748192704

  The receiver ran on Worker-1, not on the main thread, so it always
  runs on whichever thread called save().

Answer: Django signals run in the same thread as the caller.
```

## Question 3: by default, do Django signals run in the same database transaction as the caller?

**Answer: yes.** The signal is sent inside the caller's `save()`, which is
inside whatever transaction the caller has open, so the receiver runs before
the commit and shares the caller's transaction. `transaction.on_commit()` is
the supported way to defer work until after the commit.

Four things are shown:

1. Inside `transaction.atomic()` the receiver sees the caller's connection
   with `in_atomic_block=True` and `autocommit=False`.
2. A separate connection opened to the same database cannot see the row while
   the receiver is running. The `INSERT` is not committed yet.
3. If the receiver raises, the exception leaves the caller's atomic block and
   the caller's `INSERT` is rolled back with it. The row never reaches the
   database.
4. A receiver that registers `transaction.on_commit()` work shows the order:
   receiver first, then the commit, then the callback.

```python
with transaction.atomic():
    Widget(name="q3-tx").save()     # receiver runs here, before the commit
```

Output of `python manage.py q3_transaction`:

```
Q3: do Django signals run in the same database transaction as the caller?

Proof 1+2: save inside transaction.atomic() and inspect the connection
  [caller]   inside atomic block: in_atomic_block=True autocommit=False
  [receiver] in_atomic_block=True autocommit=False
  [receiver] row visible on the caller's connection: True
  [receiver] row visible from a separate connection: False

  The receiver is inside the caller's open transaction, and the row it
  just watched being inserted is still invisible to any other
  connection, because nothing has been committed yet.

Proof 3: raise inside the receiver and let the exception leave the atomic block
  [caller]   atomic block raised RuntimeError: receiver failed on purpose, after the INSERT
  [caller]   row 'q3-rollback-727a16a8' in the database afterwards: False

  The receiver's exception rolled the caller's INSERT back. That only
  happens because the receiver runs inside the caller's transaction.

Proof 4: compare when the receiver runs with when on_commit runs
  1. receiver ran (inside the caller's transaction)
  2. caller reached the end of the atomic block
  3. on_commit callback ran (at COMMIT)
  4. caller's first statement after the atomic block

  on_commit exists precisely because the signal itself runs before the
  commit. Anything that must not run inside the caller's transaction
  has to be deferred with transaction.on_commit().

Answer: by default Django signals run in the same database transaction
as the caller.
```

One caveat worth stating: this holds because Django sends `post_save` inside
the `save()` call itself, including the internal atomic block that `save()`
opens in autocommit mode. Anything that must not run inside the caller's
transaction, such as sending an email or calling a slow external API, belongs
in `transaction.on_commit()`.

## Question 4: Rectangle class

Requirements: initialised with `length: int` and `width: int`, iterable, and
iteration yields `{'length': <value>}` first, then `{'width': <value>}`.

```python
class Rectangle:
    def __init__(self, length: int, width: int) -> None:
        if not isinstance(length, int) or isinstance(length, bool):
            raise TypeError(f"length must be an int, got {type(length).__name__}")
        if not isinstance(width, int) or isinstance(width, bool):
            raise TypeError(f"width must be an int, got {type(width).__name__}")
        self.length = length
        self.width = width

    def __iter__(self):
        yield {"length": self.length}
        yield {"width": self.width}
```

`__iter__` is a generator, so the instance is iterable as many times as you
like, and the order is fixed: length, then width.

Output of `python manage.py q4_rectangle`:

```
Q4: Rectangle class

  rectangle = Rectangle(10, 5)  ->  Rectangle(length=10, width=5)

  Iterating over the instance yields, in order:
    {'length': 10}
    {'width': 5}

  list(Rectangle(10, 5)) = [{'length': 10}, {'width': 5}]

  keys in iteration order: ['length', 'width']

  Type checking is part of the contract (length:int, width:int):
    Rectangle(10.5, 5) -> TypeError: length must be an int, got float
    Rectangle(10, '5') -> TypeError: width must be an int, got str

Answer: Rectangle(length, width) is iterable and yields
{'length': ...} first, then {'width': ...}.
```

## Tests

`python manage.py test` covers the iteration order, the type checking, the
synchronous dispatch, the shared thread, the shared transaction, and the
rollback when a receiver raises.

```
  Applying proofs.0001_initial... OK
  Applying sessions.0001_initial...test_iteration_order_of_keys (proofs.tests.RectangleTests) ... ok
test_iteration_yields_length_then_width (proofs.tests.RectangleTests) ... ok
test_requires_ints (proofs.tests.RectangleTests) ... ok
test_receiver_exception_rolls_back_the_caller (proofs.tests.SignalTests) ... ok
test_signal_is_synchronous_on_the_same_thread_inside_the_transaction (proofs.tests.SignalTests) ... ok

----------------------------------------------------------------------
Ran 5 tests in 0.004s

OK
Destroying test database for alias 'default' ('file:memorydb_default?mode=memory&cache=shared')...
 OK
System check identified no issues (0 silenced).
```
