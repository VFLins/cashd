"""Transactions: the layout follows the window width."""

import pytest

pytestmark = pytest.mark.asyncio

NARROW, WIDE = 0, 1


async def resize(section, window, width: int):
    window.size = (width, 640)
    await section.rearrange_widgets()


def in_box(box, widget) -> bool:
    return widget in box.children


async def test_starts_in_the_single_column_layout(transac):
    assert getattr(transac, "layout_id", NARROW) == NARROW
    assert in_box(transac.head, transac.actions_button)
    assert in_box(transac.body, transac.customer_selector.widget)
    assert not in_box(transac.body, transac.actions_section)


async def test_wide_window_shows_two_columns(transac, window):
    await resize(transac, window, 900)
    assert transac.layout_id == WIDE
    # selector and subsections side by side, no button to switch between them
    assert in_box(transac.body, transac.customer_selector.widget)
    assert in_box(transac.body, transac.actions_section)
    assert not in_box(transac.head, transac.actions_button)
    assert not in_box(transac.head, transac.return_button)


async def test_narrow_window_shows_one_column(transac, window):
    await resize(transac, window, 900)
    await resize(transac, window, 500)
    assert transac.layout_id == NARROW
    assert in_box(transac.body, transac.customer_selector.widget)
    assert not in_box(transac.body, transac.actions_section)
    assert in_box(transac.head, transac.actions_button)


@pytest.mark.parametrize(
    "width, expected", [(420, NARROW), (739, NARROW), (740, WIDE), (741, WIDE)]
)
async def test_threshold_between_layouts_is_740px(transac, window, width, expected):
    await resize(transac, window, width)
    assert getattr(transac, "layout_id", NARROW) == expected


async def test_layout_is_not_rebuilt_while_in_the_same_range(transac, window):
    await resize(transac, window, 900)
    children = list(transac.body.children)
    await resize(transac, window, 1200)
    assert list(transac.body.children) == children


async def test_layout_can_change_back_and_forth(transac, window):
    for width, expected in [(900, WIDE), (500, NARROW), (800, WIDE), (600, NARROW)]:
        await resize(transac, window, width)
        assert transac.layout_id == expected
        assert in_box(transac.body, transac.customer_selector.widget)


async def test_selected_customer_survives_a_layout_change(transac, window):
    from .conftest import select_customer

    await select_customer(transac, 0)
    text = transac.help_msg.text
    customer_id = transac.SELECTED_CUSTOMER.Id
    await resize(transac, window, 900)
    await resize(transac, window, 500)
    assert transac.SELECTED_CUSTOMER.Id == customer_id
    assert transac.help_msg.text == text


async def test_help_message_depends_on_the_layout(transac, window):
    await resize(transac, window, 500)
    assert "botão" in transac.help_msg.text
    await resize(transac, window, 900)
    assert "botão" not in transac.help_msg.text
    assert "Selecione um cliente" in transac.help_msg.text


async def test_help_message_asks_for_a_customer_when_there_is_none(
    env, fake_app, mainwindow
):
    from cashd import pages

    section = pages.TransacSection(app=fake_app, env=env)
    assert 'Cadastre um cliente em "Novo cliente"' in section.HELP_MSG


async def test_window_smaller_than_the_minimum_is_restored(transac, window):
    window.size = (300, 200)
    await transac.ensure_window_size()
    assert window.size == window.min_size
