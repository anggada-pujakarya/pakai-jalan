package net.pujakarya.pakaijalan.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SmallFloatingActionButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.domain.Paging
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** ‹ 1 … 4 5 6 … 10 ›  — 10 cards per page. */
@Composable
fun PagerBar(page: Int, pageCount: Int, total: Int, onPage: (Int) -> Unit, modifier: Modifier = Modifier) {
    if (pageCount <= 1) return
    Column(modifier.fillMaxWidth().padding(top = 4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
            IconButton(onClick = { onPage(page - 1) }, enabled = page > 0) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, contentDescription = "Previous page")
            }
            Paging.window(page, pageCount).forEach { p ->
                if (p < 0) {
                    Text("…", modifier = Modifier.padding(horizontal = 2.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else if (p == page) {
                    FilledTonalButton(onClick = {}, modifier = Modifier.widthIn(min = 40.dp).padding(horizontal = 1.dp),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 6.dp)) {
                        Text("${p + 1}")
                    }
                } else {
                    TextButton(onClick = { onPage(p) }, modifier = Modifier.widthIn(min = 36.dp),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 4.dp)) {
                        Text("${p + 1}")
                    }
                }
            }
            IconButton(onClick = { onPage(page + 1) }, enabled = page < pageCount - 1) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Next page")
            }
        }
        val first = page * Paging.PAGE_SIZE + 1
        val last = minOf(total, (page + 1) * Paging.PAGE_SIZE)
        Text("$first–$last of $total · page ${page + 1}/$pageCount", style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Small "back to top" button shown once the list is scrolled. */
@Composable
fun BackToTop(visible: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    AnimatedVisibility(visible = visible, enter = fadeIn(), exit = fadeOut(), modifier = modifier) {
        SmallFloatingActionButton(onClick = onClick) {
            Icon(Icons.Filled.KeyboardArrowUp, contentDescription = "Back to top", modifier = Modifier.size(22.dp))
        }
    }
}
