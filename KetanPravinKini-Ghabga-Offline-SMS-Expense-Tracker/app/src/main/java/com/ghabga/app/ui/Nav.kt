package com.ghabga.app.ui

import com.ghabga.app.i18n.tr
import androidx.compose.animation.AnimatedContentTransitionScope
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.graphics.graphicsLayer
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.first
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AccountBalanceWallet
import androidx.compose.material.icons.rounded.BarChart
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.ghabga.app.ui.components.LiveTxnTiles
import com.ghabga.app.ui.screens.AccountDetailScreen
import com.ghabga.app.ui.screens.ApplianceDetailScreen
import com.ghabga.app.ui.screens.ApplianceEditScreen
import com.ghabga.app.ui.screens.AppliancesScreen
import com.ghabga.app.ui.screens.BackupScreen
import com.ghabga.app.ui.screens.StoryScreen
import com.ghabga.app.ui.screens.AccountsScreen
import com.ghabga.app.ui.screens.ActivityScreen
import com.ghabga.app.ui.screens.AddTxnScreen
import com.ghabga.app.ui.screens.BillsScreen
import com.ghabga.app.ui.screens.BudgetsScreen
import com.ghabga.app.ui.screens.CategoriesScreen
import com.ghabga.app.ui.screens.EventsScreen
import com.ghabga.app.ui.screens.HomeScreen
import com.ghabga.app.ui.screens.InsightsScreen
import com.ghabga.app.ui.screens.MoreScreen
import com.ghabga.app.ui.screens.ReportSmsScreen
import com.ghabga.app.ui.screens.SettingsScreen
import com.ghabga.app.ui.screens.SplitScreen
import com.ghabga.app.ui.screens.SplitsScreen
import com.ghabga.app.ui.screens.TxnDetailScreen
import com.ghabga.app.ui.theme.G

private data class Tab(val route: String, val label: String, val icon: ImageVector)

private val tabs get() = listOf(
    Tab("home", tr("Home"), Icons.Rounded.Home),
    Tab("activity", tr("Activity"), Icons.Rounded.ReceiptLong),
    Tab("insights", tr("Insights"), Icons.Rounded.BarChart),
    Tab("accounts", tr("Accounts"), Icons.Rounded.AccountBalanceWallet),
)

@Composable
fun GhabgaNav(vm: AppViewModel, startRoute: String?, onRouteConsumed: () -> Unit) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route ?: "home"
    val snack = remember { SnackbarHostState() }
    val toast by vm.toast.collectAsState()
    val pager = rememberPagerState { tabs.size }
    val scope = rememberCoroutineScope()

    LaunchedEffect(toast) { toast?.let { snack.showSnackbar(it); vm.toastShown() } }
    LaunchedEffect(startRoute) {
        if (startRoute != null) { nav.navigate(startRoute); onRouteConsumed() }
    }
    // Once a week, on the first open, the quick summary shows itself.
    var autoSummaryChecked by androidx.compose.runtime.saveable.rememberSaveable { androidx.compose.runtime.mutableStateOf(false) }
    LaunchedEffect(Unit) {
        if (autoSummaryChecked) return@LaunchedEffect
        autoSummaryChecked = true
        kotlinx.coroutines.withTimeoutOrNull(8_000) { androidx.compose.runtime.snapshotFlow { vm.txns.value.size }.first { it >= 5 } } ?: return@LaunchedEffect
        kotlinx.coroutines.delay(900)
        val s = vm.settings.value
        if (s.weeklySummary && s.lastSummaryWeek != Summary.weekKey() && startRoute == null && nav.currentDestination?.route == "home") nav.navigate("summary")
    }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        val reduce = com.ghabga.app.ui.theme.LocalReduceMotion.current
        val dur = if (reduce) 150 else 380
        NavHost(
            nav, startDestination = "home",
            enterTransition = { if (reduce) fadeIn(tween(dur)) else slideIntoContainer(AnimatedContentTransitionScope.SlideDirection.Start, tween(dur, easing = FastOutSlowInEasing)) + fadeIn(tween(dur)) },
            exitTransition = { if (reduce) fadeOut(tween(dur)) else slideOutOfContainer(AnimatedContentTransitionScope.SlideDirection.Start, tween(dur, easing = FastOutSlowInEasing)) { it / 4 } + fadeOut(tween(dur)) },
            popEnterTransition = { if (reduce) fadeIn(tween(dur)) else slideIntoContainer(AnimatedContentTransitionScope.SlideDirection.End, tween(dur, easing = FastOutSlowInEasing)) { it / 4 } + fadeIn(tween(dur)) },
            popExitTransition = { if (reduce) fadeOut(tween(dur)) else slideOutOfContainer(AnimatedContentTransitionScope.SlideDirection.End, tween(dur, easing = FastOutSlowInEasing)) + fadeOut(tween(dur)) },
        ) {
            composable("home") { MainTabs(vm, nav, pager) }
            composable(
                "activity?q={q}&cat={cat}&acct={acct}",
                arguments = listOf(
                    navArgument("q") { type = NavType.StringType; defaultValue = "" },
                    navArgument("cat") { type = NavType.LongType; defaultValue = -1L },
                    navArgument("acct") { type = NavType.LongType; defaultValue = -1L },
                ),
            ) { e ->
                ActivityScreen(vm, nav, e.arguments?.getString("q") ?: "", e.arguments?.getLong("cat") ?: -1, e.arguments?.getLong("acct") ?: -1, pushed = true)
            }
            composable("more") { MoreScreen(vm, nav) }
            composable("txn/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) { e ->
                TxnDetailScreen(vm, nav, e.arguments!!.getLong("id"))
            }
            composable("add?income={income}", arguments = listOf(navArgument("income") { type = NavType.BoolType; defaultValue = false })) { e ->
                AddTxnScreen(vm, nav, e.arguments?.getBoolean("income") ?: false)
            }
            composable("account/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) { e ->
                AccountDetailScreen(vm, nav, e.arguments!!.getLong("id"))
            }
            composable("budgets") { BudgetsScreen(vm, nav) }
            composable("bills") { BillsScreen(vm, nav) }
            composable("events") { EventsScreen(vm, nav) }
            composable("categories") { CategoriesScreen(vm, nav) }
            composable("split/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) { e ->
                SplitScreen(vm, nav, e.arguments!!.getLong("id"))
            }
            composable("splits") { SplitsScreen(vm, nav) }
            composable("report") { ReportSmsScreen(vm, nav) }
            composable("settings") { SettingsScreen(vm, nav) }
            composable("appliances") { AppliancesScreen(vm, nav) }
            composable("appliance/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) { e ->
                ApplianceDetailScreen(vm, nav, e.arguments!!.getLong("id"))
            }
            composable(
                "appliance_edit?id={id}&txn={txn}&scan={scan}",
                arguments = listOf(
                    navArgument("id") { type = NavType.LongType; defaultValue = 0L },
                    navArgument("txn") { type = NavType.LongType; defaultValue = 0L },
                    navArgument("scan") { type = NavType.BoolType; defaultValue = false },
                ),
            ) { e ->
                ApplianceEditScreen(vm, nav, e.arguments?.getLong("id") ?: 0, e.arguments?.getLong("txn") ?: 0, e.arguments?.getBoolean("scan") ?: false)
            }
            composable(
                "story",
                enterTransition = { scaleIn(tween(450), initialScale = 0.85f) + fadeIn(tween(450)) },
                exitTransition = { scaleOut(tween(300), targetScale = 0.9f) + fadeOut(tween(300)) },
                popExitTransition = { scaleOut(tween(300), targetScale = 0.9f) + fadeOut(tween(300)) },
            ) { StoryScreen(vm, nav) }
            composable("backup") { BackupScreen(vm, nav) }
            composable(
                "summary",
                enterTransition = { scaleIn(tween(480), initialScale = 0.8f) + fadeIn(tween(480)) },
                exitTransition = { scaleOut(tween(300), targetScale = 0.9f) + fadeOut(tween(300)) },
                popExitTransition = { scaleOut(tween(300), targetScale = 0.9f) + fadeOut(tween(300)) },
            ) { com.ghabga.app.ui.screens.SummaryScreen(vm, nav) }
            composable("value") { com.ghabga.app.ui.screens.ValueScreen(vm, nav) }
            composable("region") { com.ghabga.app.ui.screens.RegionScreen(vm, nav) }
            composable("intro") { com.ghabga.app.ui.screens.IntroReplay(onDone = { nav.popBackStack() }, onRestore = { nav.popBackStack(); nav.navigate("backup") }) }
            composable("health") { com.ghabga.app.ui.screens.HealthScreen(vm, nav) }
            composable("statement") { com.ghabga.app.ui.screens.StatementScreen(vm, nav) }
            composable("themes") { com.ghabga.app.ui.screens.ThemeScreen(vm, nav) }
            composable("security") { com.ghabga.app.ui.screens.SecurityScreen(vm, nav) }
            composable("order_access") { com.ghabga.app.ui.screens.OrderAccessScreen(vm, nav) }
            composable("bank_alerts") { com.ghabga.app.ui.screens.BankAlertsScreen(vm, nav) }
            composable("legal/{which}") { e -> com.ghabga.app.ui.screens.LegalScreen(nav, e.arguments?.getString("which") ?: "privacy") }
        }

        val showBar = route == "home"
        AnimatedVisibility(
            showBar, Modifier.align(Alignment.BottomCenter),
            enter = slideInVertically { it } + fadeIn(), exit = slideOutVertically { it } + fadeOut(),
        ) { FloatingBar(pager.targetPage, nav) { i -> scope.launch { pager.animateScrollToPage(i) } } }

        if (route != "story" && route != "summary" && route != "intro") LiveTxnTiles(vm, onOpen = { nav.navigate("txn/$it") }, modifier = Modifier.align(Alignment.TopCenter))

        SnackbarHost(snack, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = if (showBar) 84.dp else 16.dp))
    }
}

/** Main sections live in one swipeable pager; other screens ask for a section through here. */
object TabBus {
    val request = kotlinx.coroutines.flow.MutableStateFlow<Int?>(null)
}

fun NavHostController.goTab(route: String) {
    val i = tabs.indexOfFirst { it.route == route }.coerceAtLeast(0)
    TabBus.request.value = i
    if (currentDestination?.route != "home") popBackStack("home", inclusive = false)
}

/** Home · Activity · Insights · Accounts — swipe left/right between them; pages tilt and fade as they slide. */
@Composable
private fun MainTabs(vm: AppViewModel, nav: NavHostController, pager: androidx.compose.foundation.pager.PagerState) {
    val req by TabBus.request.collectAsState()
    LaunchedEffect(req) { req?.let { pager.animateScrollToPage(it); TabBus.request.value = null } }
    val scope = rememberCoroutineScope()
    androidx.activity.compose.BackHandler(enabled = pager.currentPage != 0) { scope.launch { pager.animateScrollToPage(0) } }
    val reduce = com.ghabga.app.ui.theme.LocalReduceMotion.current
    HorizontalPager(pager, Modifier.fillMaxSize(), beyondViewportPageCount = 1, key = { tabs[it].route }) { page ->
        Box(
            Modifier.fillMaxSize().graphicsLayer {
                if (reduce) return@graphicsLayer
                val off = ((pager.currentPage - page) + pager.currentPageOffsetFraction).coerceIn(-1f, 1f)
                val f = 1f - kotlin.math.abs(off)
                alpha = 0.55f + 0.45f * f
                val sc = 0.9f + 0.1f * f
                scaleX = sc; scaleY = sc
                rotationY = off * -8f
                cameraDistance = 16f * density
            },
        ) {
            when (page) {
                0 -> HomeScreen(vm, nav)
                1 -> ActivityScreen(vm, nav, "", -1, -1)
                2 -> InsightsScreen(vm, nav)
                else -> AccountsScreen(vm, nav)
            }
        }
    }
}

@Composable
private fun FloatingBar(selected: Int, nav: NavHostController, onTab: (Int) -> Unit) {
    Row(
        Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Surface(
            Modifier.weight(1f).height(60.dp).shadow(12.dp, CircleShape, ambientColor = G.colors.heroDeep, spotColor = G.colors.heroDeep),
            shape = CircleShape, color = MaterialTheme.colorScheme.surfaceContainerLowest,
        ) {
            Row(Modifier.padding(6.dp), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                tabs.forEachIndexed { i, t ->
                    val sel = i == selected
                    Row(
                        Modifier.clip(CircleShape)
                            .background(if (sel) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerLowest)
                            .clickable { onTab(i) }
                            .padding(horizontal = if (sel) 14.dp else 12.dp, vertical = 12.dp)
                            .animateContentSize(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val bounce by androidx.compose.animation.core.animateFloatAsState(if (sel) 1.15f else 1f,
                            androidx.compose.animation.core.spring(dampingRatio = 0.35f, stiffness = 500f), label = "tab")
                        Icon(t.icon, t.label, Modifier.size(22.dp).graphicsLayer { scaleX = bounce; scaleY = bounce }, tint = if (sel) MaterialTheme.colorScheme.onPrimaryContainer else G.colors.muted)
                        // With large text / display size there's no room for the label: icon only.
                        if (sel && androidx.compose.ui.platform.LocalDensity.current.fontScale < 1.2f) {
                            Spacer(Modifier.width(6.dp))
                            Text(t.label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onPrimaryContainer, maxLines = 1)
                        }
                    }
                }
            }
        }
        Spacer(Modifier.width(10.dp))
        Box(
            Modifier.size(60.dp).shadow(12.dp, CircleShape).clip(CircleShape).background(MaterialTheme.colorScheme.primary).clickable { nav.navigate("add") },
            contentAlignment = Alignment.Center,
        ) { Icon(Icons.Rounded.Add, tr("Add transaction"), tint = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.size(28.dp)) }
    }
}
